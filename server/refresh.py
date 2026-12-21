#!/usr/bin/env python3
"""Daily refresh: pull the homepage minimum from TMDB and write the
server catalog.

Since Dec 12, 2026 (Carlos's call) the catalog keeps ONLY what the
three homepage rows need: the weekly trending list plus the first
POPULAR_PAGES pages each of popular movies and popular TV — enough
that the Trending / Movies / TV rows (40 posters each) stay full
after titles with no listings anywhere are hidden, with a small
buffer. Every catalogued title is "full" (per-country watch
providers baked in); there is no lite tier anymore. Everything
beyond the homepage is pulled in realtime by the app (live TMDB
search + live provider lookups), so the catalog stays small, the
page stays fast, and nothing else is lost.

Run by cron daily; also safe to run by hand."""
import json, os, sys, datetime
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tmdb_client

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "data", "catalog.json")

FULL_LIMIT = 1500
POPULAR_PAGES = 3  # 60 popular movies + 60 popular TV: rows need 40 each
TOP_RATED_PAGES = 0  # top-rated no longer sourced (Dec 12 trim)
PER_PAGE = 20
FREE_REGIONS = ["US", "GB", "CA", "AU", "ES", "MX", "BR", "AR", "UY", "DE", "FR", "IT"]
FREE_CAP = 120  # max NEW titles the free source may add per refresh
LITE_OVERVIEW_CHARS = 200


def _key(t):
    # TMDB ids are only unique within a media type.
    return (t["media_type"], t["id"])


def _dedupe(titles, seen):
    out = []
    for t in titles:
        if not t.get("title") or _key(t) in seen:
            continue
        seen.add(_key(t))
        out.append(t)
    return out


def _round_robin(lists):
    out, i = [], 0
    while True:
        progressed = False
        for lst in lists:
            if i < len(lst):
                out.append(lst[i])
                progressed = True
        if not progressed:
            return out
        i += 1


def main(full_limit=FULL_LIMIT, popular_pages=POPULAR_PAGES,
         top_rated_pages=TOP_RATED_PAGES):
    seen = set()
    pop_m = tmdb_client.popular("movie", pages=popular_pages)
    pop_t = tmdb_client.popular("tv", pages=popular_pages)
    # Homepage minimum only, in rail order: trending first (the
    # Trending row takes the head of the list), then popular movies,
    # then popular TV. Dedupe keeps the first occurrence.
    pool = _dedupe(tmdb_client.trending(20) + pop_m + pop_t, seen)
    # Free-row enrichment (Carlos, Dec 14, 2026): the trimmed catalog
    # held only a handful of free titles per country, so the "Free in
    # {country}" homepage row could not fill or scroll. Pull the most
    # popular free (ad-supported / free-tier) titles per key region
    # and add up to FREE_CAP titles the base pool does not already
    # have; each still gets providers for every country, so one
    # region's free hits enrich every country's row.
    free_lists = []
    for region in FREE_REGIONS:
        for kind in ("movie", "tv"):
            try:
                free_lists.append(tmdb_client.discover_free(region, kind))
            except Exception as e:
                print(f"free discover skip {region} {kind}: {e}")
    free_new = _dedupe(_round_robin(free_lists), seen)[:FREE_CAP]
    pool += free_new
    print(f"free enrichment: +{len(free_new)} titles")
    # Editor's recommend row (Carlos, Dec 21, 2026): the curated picks
    # in editors-picks.json must always be in the catalog, so the
    # homepage's top row never depends on the daily trending/popular
    # churn. Picks already in the pool keep their place; missing ones
    # are fetched by id and appended — display order comes from the
    # "ed" rank republish_pages.py stamps on, not catalog position.
    try:
        with open(os.path.join(HERE, "editors-picks.json")) as f:
            picks = json.load(f)
    except Exception as e:
        print(f"editor picks unreadable, skipped: {e}")
        picks = []
    have = {(t["media_type"], t["id"]) for t in pool}
    added = 0
    for p in picks:
        key = (p["kind"], int(p["id"]))
        if key in have:
            continue
        try:
            pool.append(tmdb_client.details(key[1], key[0]))
            have.add(key)
            added += 1
        except Exception as e:
            print(f"editor pick skip {key}: {e}")
    print(f"editor picks: {len(picks)} curated, +{added} fetched by id")
    catalog = []
    for t in pool[:full_limit]:
        try:
            t = dict(t)
            t["providers"] = tmdb_client.providers(t["id"], t["media_type"])
            catalog.append(t)
            print(f"ok {t['media_type']} {t['id']} {t['title']}: "
                  f"{len(t['providers'])} countries")
        except Exception as e:
            print(f"skip {t.get('title')}: {e}")
    n_full = len(catalog)
    for t in pool[full_limit:]:
        t = dict(t)
        t["overview"] = (t.get("overview") or "")[:LITE_OVERVIEW_CHARS]
        t["lite"] = True
        # Providers are fetched for lite titles too, stored under
        # providers_extra: the app ships them in a separate lazy-loaded
        # file so Service/Country/Way filters can match lite titles
        # without bloating the main catalog file.
        try:
            t["providers_extra"] = tmdb_client.providers(
                t["id"], t["media_type"])
            print(f"ok-extra {t['media_type']} {t['id']} {t['title']}: "
                  f"{len(t['providers_extra'])} countries")
        except Exception as e:
            print(f"skip-extra {t.get('title')}: {e}")
        catalog.append(t)
    doc = {
        "source": "TMDB (watch provider data by JustWatch)",
        "fetched_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "titles": catalog,
    }
    with open(OUT, "w") as f:
        json.dump(doc, f)
    print(f"wrote {OUT}: {len(catalog)} titles "
          f"({n_full} full, {len(catalog) - n_full} lite)")


if __name__ == "__main__":
    main()
