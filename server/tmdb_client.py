"""Shared TMDB client for the Where to Where server (public version).

Reads your TMDB API key from the TMDB_API_KEY environment variable.
Get a free key at https://www.themoviedb.org/settings/api and run:

    TMDB_API_KEY=your_key python3 refresh.py
"""
import json, os, urllib.parse, urllib.request

KEY = os.environ.get("TMDB_API_KEY", "")
BASE = "https://api.themoviedb.org/3"


def get(path, params=None, timeout=90):
    if not KEY:
        raise RuntimeError("TMDB_API_KEY is not set")
    url = BASE + path + "?api_key=" + urllib.parse.quote(KEY)
    if params:
        url += "&" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def search(query, media_type="multi"):
    data = get(f"/search/{media_type}", {"query": query, "include_adult": "false"})
    out = []
    for r in data.get("results", []):
        if r.get("media_type") not in ("movie", "tv") and media_type == "multi":
            continue
        out.append({
            "id": r.get("id"),
            "media_type": r.get("media_type") or media_type,
            "title": r.get("title") or r.get("name"),
            "year": (r.get("release_date") or r.get("first_air_date") or "")[:4],
            "rating": r.get("vote_average"),
            "overview": (r.get("overview") or "")[:400],
            "poster": ("https://image.tmdb.org/t/p/w342" + r["poster_path"]) if r.get("poster_path") else None,
            "genres": r.get("genre_ids") or [],
            "original_language": r.get("original_language") or "",
        })
    return out


def providers(tmdb_id, media_type):
    data = get(f"/{media_type}/{tmdb_id}/watch/providers")
    results = data.get("results", {})
    slim = {}
    for region, offers in results.items():
        entry = {k: [p["provider_name"] for p in offers.get(k, [])]
                 for k in ("flatrate", "free", "rent", "buy", "ads") if offers.get(k)}
        if entry:
            slim[region] = entry
    return slim


def trending(limit=20):
    data = get("/trending/all/week")
    out = []
    for r in data.get("results", [])[:limit]:
        out.append({
            "id": r.get("id"),
            "media_type": r.get("media_type"),
            "title": r.get("title") or r.get("name"),
            "year": (r.get("release_date") or r.get("first_air_date") or "")[:4],
            "rating": r.get("vote_average"),
            "overview": (r.get("overview") or "")[:400],
            "poster": ("https://image.tmdb.org/t/p/w342" + r["poster_path"]) if r.get("poster_path") else None,
            "genres": r.get("genre_ids") or [],
            "original_language": r.get("original_language") or "",
        })
    return out


def _listed(media_type, endpoint, pages):
    out = []
    for page in range(1, pages + 1):
        data = get(f"/{media_type}/{endpoint}", {"page": page})
        for r in data.get("results", []):
            out.append({
                "id": r.get("id"),
                "media_type": media_type,
                "title": r.get("title") or r.get("name"),
                "year": (r.get("release_date") or r.get("first_air_date") or "")[:4],
                "rating": r.get("vote_average"),
                "overview": (r.get("overview") or "")[:400],
                "poster": ("https://image.tmdb.org/t/p/w342" + r["poster_path"]) if r.get("poster_path") else None,
            "genres": r.get("genre_ids") or [],
            "original_language": r.get("original_language") or "",
            })
    return out


def details(tmdb_id, media_type):
    """One title's catalog entry by id. Used for the curated Editor's
    recommend picks (editors-picks.json), which must be in the catalog
    even when TMDB's trending/popular lists don't carry them."""
    r = get(f"/{media_type}/{tmdb_id}")
    return {
        "id": r.get("id"),
        "media_type": media_type,
        "title": r.get("title") or r.get("name"),
        "year": (r.get("release_date") or r.get("first_air_date") or "")[:4],
        "rating": r.get("vote_average"),
        "overview": (r.get("overview") or "")[:400],
        "poster": ("https://image.tmdb.org/t/p/w342" + r["poster_path"]) if r.get("poster_path") else None,
        "genres": [g["id"] for g in r.get("genres") or []],
        "original_language": r.get("original_language") or "",
    }

def popular(media_type, pages=1):
    return _listed(media_type, "popular", pages)


def top_rated(media_type, pages=1):
    return _listed(media_type, "top_rated", pages)


def discover_free(region, media_type, pages=1):
    """Most popular titles watchable for free (ad-supported or free
    tiers) in one region, via TMDB discover watch-provider filters."""
    out = []
    for page in range(1, pages + 1):
        data = get(f"/discover/{media_type}", {
            "watch_region": region,
            "with_watch_monetization_types": "free",
            "sort_by": "popularity.desc",
            "page": page,
        })
        for r in data.get("results", []):
            out.append({
                "id": r.get("id"),
                "media_type": media_type,
                "title": r.get("title") or r.get("name"),
                "year": (r.get("release_date") or r.get("first_air_date") or "")[:4],
                "rating": r.get("vote_average"),
                "overview": (r.get("overview") or "")[:400],
                "poster": ("https://image.tmdb.org/t/p/w342" + r["poster_path"]) if r.get("poster_path") else None,
                "genres": r.get("genre_ids") or [],
                "original_language": r.get("original_language") or "",
            })
    return out

def popular(media_type, pages=1):
    return _listed(media_type, "popular", pages)

def top_rated(media_type, pages=1):
    return _listed(media_type, "top_rated", pages)
