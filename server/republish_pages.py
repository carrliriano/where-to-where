#!/usr/bin/env python3
"""Republish Where to Where to GitHub Pages from the fresh TMDB catalog.

The Pages copy (carrliriano.github.io/where-to-where/) is a two-file
export of the app (split Dec 11, 2026 so the shell loads fast and the
catalog file is cached on its own):

  index.html       the app shell; loads the catalog via
                   <script src="catalog-data.js?v=YYYY-MM-DD"> and reads
                   it as `var SERVER_TITLES = window.WTW_CATALOG || [];`
  catalog-data.js  `window.WTW_CATALOG = [...]` — the daily catalog in
                   embedded format (see to_embedded below).

The daily refresh (refresh.py) rewrites data/catalog.json; this script
rebuilds both files from that catalog so the Pages copy stays fresh.

Transform catalog -> embedded entry (matches the artifact build):
  id:     "<kind>-<id>" (e.g. "movie-106"), tmdb: <id>, kind: media_type,
          source: "server", jw: null. The kind prefix matters: TMDB ids
          are only unique within a media type, and the app looks titles
          up by this id — "tmdb-106" made Predator (movie 106) open
          The Andy Griffith Show (tv 106). 35 such collisions existed
          in the 2,367-title catalog.
  avail:  providers per country, keys renamed flatrate->s, free->f,
          rent->r, buy->b; TMDB "ads" merges into "s" (deduped,
          flatrate order first). All four keys always present.
  poster: the catalog's TMDB CDN URL, EXCEPT:
          - the 4 share-check-flagged titles stay poster-less (None):
            Breeder, Sex Drive, Locke & Key, Number 96
          - titles whose current embedded poster is an embedded
            data:image keep it (none remain in the current file — the
            Dec 10 Pages export swapped the last two, Radio Star and
            9-1-1, to TMDB CDN URLs, so the preserved-count check below
            is measured against the current data instead of hard-coded).
  color:  preserved per title from the current data; brand-new titles
          get PALETTE[tmdb_id % len(PALETTE)] (deterministic).
  lite:   catalog titles flagged lite (metadata only, no providers in
          the catalog) embed with avail {} and "lite": true; the app
          loads their availability live when their Details open.

Also fixes the Dec 10 export bug where the 3 titles right after a
flagged title inherited the flagged title's poster (Backrooms showed
Breeder's poster, The Dark Knight Rises showed Sex Drive's, NPR Tiny
Desk Concerts showed Number 96's) — posters are assigned by tmdb id
here, so that shift cannot recur.

Date stamps ("2026-12-10") — including the catalog-data.js?v= cache
stamp — and the "N titles pulled from TMDB" line are updated to the
new catalog's fetched_at date and title count.

Safety: the script verifies the rebuilt files before writing them —
title count/order, poster rules, avail mapping, unique ids, the split
wiring (script tag + preload + reference + missing-catalog guard),
render-server URL present, no new data:image posters. It exits
non-zero without writing anything if a check fails.

Usage: python3 republish_pages.py [--out PATH] [--data-out PATH]
                                 [--template PATH] [--catalog PATH]
"""
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
TEMPLATE = HERE / "pages-app" / "index.html"
DATA_OUT = HERE / "pages-app" / "catalog-data.js"
PROVIDERS_OUT = HERE / "pages-app" / "catalog-providers.js"
HEAVY_OUT = HERE / "pages-app" / "catalog-heavy.js"
CATALOG = HERE / "data" / "catalog.json"

# Titles whose poster art tripped the share image check (Dec 10, 2026).
# They keep the app's plain color-panel look instead of poster art.
FLAGGED_NO_POSTER = {"Breeder", "Sex Drive", "Locke & Key", "Number 96"}

PALETTE = [
    "#0369a1", "#0e7490", "#111827", "#155e75", "#15803d",
    "#166534", "#1e3a8a", "#292524", "#312e81", "#374151",
    "#3f6212", "#4c1d95", "#6d28d9", "#713f12", "#78350f",
    "#7c2d12", "#7f1d1d", "#9d174d", "#b45309", "#be185d",
]

API_URL = "https://api.wheretowhere.org"
REF_BLOCK = "var SERVER_TITLES = window.WTW_CATALOG || [];"

# Editor's recommend picks (Carlos, Dec 21, 2026): editors-picks.json
# is the curated list, in display order. Entries get an "ed" rank
# (1-based) so the app can build the homepage's top row in exactly
# that order; refresh.py guarantees every pick is in the catalog.
EDITORS_PICKS = HERE / "editors-picks.json"


def _editor_ranks():
    try:
        picks = json.loads(EDITORS_PICKS.read_text(encoding="utf-8"))
    except Exception:
        return {}
    return {(p["kind"], int(p["id"])): i + 1 for i, p in enumerate(picks)}


EDITOR_RANK = _editor_ranks()


def merge_stream(offers):
    """flatrate + ads, deduped, flatrate order first."""
    seen, out = set(), []
    for name in offers.get("flatrate", []) + offers.get("ads", []):
        if name not in seen:
            seen.add(name)
            out.append(name)
    return out


def avail_of(providers):
    avail = {}
    for country, offers in providers.items():
        avail[country] = {
            "s": merge_stream(offers),
            "f": list(offers.get("free", [])),
            "r": list(offers.get("rent", [])),
            "b": list(offers.get("buy", [])),
        }
    return avail


def to_embedded(title, existing):
    tmdb_id = title["id"]
    avail = avail_of(title.get("providers") or {})
    if title["title"] in FLAGGED_NO_POSTER:
        poster = None
    elif existing is not None and isinstance(existing.get("poster"), str) \
            and existing["poster"].startswith("data:image"):
        poster = existing["poster"]
    else:
        poster = title.get("poster")
    color = existing["color"] if existing is not None and existing.get("color") \
        else PALETTE[tmdb_id % len(PALETTE)]
    entry = {
        "id": f"{title.get('media_type')}-{tmdb_id}",
        "tmdb": tmdb_id,
        "title": title["title"],
        "year": int(title["year"]) if title.get("year") else title.get("year"),
        "kind": title.get("media_type"),
        "color": color,
        "rating": title.get("rating"),
        "overview": title.get("overview"),
        "poster": poster,
        "g": title.get("genres") or [],
        "ol": title.get("original_language") or "",
        "source": "server",
        "jw": None,
        "avail": avail,
    }
    rank = EDITOR_RANK.get((title.get("media_type"), tmdb_id))
    if rank:
        entry["ed"] = rank
    if title.get("lite"):
        entry["lite"] = True
    return entry


def scan_array(text, i):
    """Bracket-aware scan of a JSON array starting at text[i] == '['.
    Returns the index just past the closing ']'."""
    assert text[i] == "[", "not an array literal"
    depth, in_str, esc = 0, False, False
    j = i
    while j < len(text):
        ch = text[j]
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
        else:
            if ch == '"':
                in_str = True
            elif ch == "[":
                depth += 1
            elif ch == "]":
                depth -= 1
                if depth == 0:
                    break
        j += 1
    if depth != 0:
        raise ValueError("unbalanced array")
    return j + 1


def extract_server_block(template):
    """Return (start, end, parsed_list_or_None) for the SERVER_TITLES
    statement in the shell. Two forms:
      legacy: var SERVER_TITLES = [...];        -> parsed list
      split:  var SERVER_TITLES = window.WTW_CATALOG || [];  -> None
              (current entries then come from catalog-data.js)
    """
    marker = "var SERVER_TITLES = "
    start = template.find(marker)
    if start < 0:
        return None
    i = start + len(marker)
    if template[i] == "[":
        end = scan_array(template, i)
        parsed = json.loads(template[i:end])
        if template[end] == ";":
            end += 1
        return start, end, parsed
    ref = "window.WTW_CATALOG || [];"
    if template.startswith(ref, i):
        return start, i + len(ref), None
    return None


def read_data_file(path):
    """Parse catalog-data.js (`window.WTW_CATALOG = [...];`)."""
    text = Path(path).read_text(encoding="utf-8")
    marker = "window.WTW_CATALOG = "
    i = text.find(marker)
    if i < 0:
        return None
    j = scan_array(text, i + len(marker))
    return json.loads(text[i + len(marker):j])


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--template", default=str(TEMPLATE))
    ap.add_argument("--catalog", default=str(CATALOG))
    ap.add_argument("--out", default=str(TEMPLATE))
    ap.add_argument("--data-out", default=str(DATA_OUT))
    ap.add_argument("--providers-out", default=str(PROVIDERS_OUT))
    ap.add_argument("--heavy-out", default=str(HEAVY_OUT))
    args = ap.parse_args()

    template = Path(args.template).read_text(encoding="utf-8")
    catalog = json.loads(Path(args.catalog).read_text(encoding="utf-8"))
    titles = catalog["titles"]
    fetched_at = catalog.get("fetched_at", "")
    build_date = fetched_at[:10]  # YYYY-MM-DD (UTC date of the refresh)
    # Unique-per-publish cache stamp (date + UTC HHMM of this run): every
    # republish gives the data files fresh URLs, so a browser (especially
    # iOS Safari) can never serve a stale mix of shell and data files.
    stamp = build_date + "-" + datetime.now(timezone.utc).strftime("%H%M")

    # Current embedded entries, keyed by (kind, tmdb id) — TMDB ids are
    # only unique within a media type — to preserve color/poster. In
    # split form they live in catalog-data.js; in legacy form, in the
    # template itself.
    found = extract_server_block(template)
    if not found:
        sys.exit("FATAL: SERVER_TITLES statement not found in template")
    block_start, block_end, current = found
    if current is None:
        data_path = Path(args.data_out)
        current = read_data_file(data_path) if data_path.exists() else []
        if current is None:
            sys.exit(f"FATAL: could not parse {data_path}")
    existing = {(e.get("kind"), e["tmdb"]): e for e in current}

    embedded = [to_embedded(t, existing.get((t.get("media_type"), t["id"])))
                for t in titles]

    # Lite titles' providers ship separately (catalog-providers.js),
    # lazy-loaded by the app when a Service/Country/Way filter is used,
    # so filters can match lite titles too.
    extra = {}
    for t, e in zip(titles, embedded):
        if t.get("lite") and t.get("providers_extra"):
            extra[e["id"]] = avail_of(t["providers_extra"])

    # Fast-paint split (Dec 12, 2026): catalog-data.js ships LIGHT entries
    # (no avail, no overview — the two heavy fields) so the page paints
    # immediately; catalog-heavy.js carries {overview, avail} per title
    # and merges in the background. Light entries gain two baked facts:
    # "offers" (any offer anywhere, from providers or providers_extra —
    # keeps theater-only hiding and counts correct before the merge) and
    # "heavy": True (this title has heavy data to merge).
    heavy = {}
    light = []
    for t, e in zip(titles, embedded):
        hd = {"overview": t.get("overview")}
        if t.get("saga"):
            hd["saga"] = t["saga"]
        if not t.get("lite"):
            hd["avail"] = e["avail"]
        heavy[e["id"]] = hd
        src = e["avail"] if not t.get("lite") else extra.get(e["id"], {})
        offers = any(any(cell.get(w) for w in ("s", "f", "r", "b"))
                     for cell in src.values())
        le = {k: v for k, v in e.items() if k not in ("avail", "overview")}
        le["avail"] = {}  # the client assumes avail always exists (lite did this too)
        le["offers"] = offers
        # fc: countries where this title is free. Baked into the light
        # entry so the "Free in {country}" rail can render at first
        # paint instead of waiting for the heavy merge (Dec 14, 2026).
        le["fc"] = sorted(cc for cc, cell in src.items() if cell.get("f"))
        le["heavy"] = True
        light.append(le)

    # Dictionary encoding (Dec 14, 2026): service names repeat
    # thousands of times across titles and countries, and they were
    # most of the heavy file's bytes. Ship each name once in "d"
    # (most frequent first) and let avail cells reference indexes
    # under "t"; the client decodes during the heavy merge, so the
    # merged catalog is byte-identical to before. Verification below
    # runs against heavy_check, the decoded form of heavy_out.
    from collections import Counter
    _counts = Counter()
    for _hd in heavy.values():
        for _cell in (_hd.get("avail") or {}).values():
            for _names in _cell.values():
                _counts.update(_names)
    svc_dict = [n for n, _c in sorted(_counts.items(), key=lambda kv: (-kv[1], kv[0]))]
    svc_index = {n: i for i, n in enumerate(svc_dict)}
    def _enc(avail):
        return {cc: {w: [svc_index[n] for n in names] for w, names in cell.items()}
                for cc, cell in avail.items()}
    def _dec(enc_avail):
        return {cc: {w: [svc_dict[i] for i in idxs] for w, idxs in cell.items()}
                for cc, cell in enc_avail.items()}
    heavy_enc = {}
    for _tid, _hd in heavy.items():
        _e = {"overview": _hd.get("overview")}
        if "saga" in _hd:
            _e["saga"] = _hd["saga"]
        if "avail" in _hd:
            _e["avail"] = _enc(_hd["avail"])
        heavy_enc[_tid] = _e
    heavy_out = {"d": svc_dict, "t": heavy_enc}
    heavy_check = {}
    for _tid, _e in heavy_enc.items():
        _c = {"overview": _e.get("overview")}
        if "saga" in _e:
            _c["saga"] = _e["saga"]
        if "avail" in _e:
            _c["avail"] = _dec(_e["avail"])
        heavy_check[_tid] = _c

    # --- verification before writing anything ---
    errors = []
    if len(embedded) != len(titles):
        errors.append(f"count mismatch: {len(embedded)} vs {len(titles)}")
    if [e["title"] for e in embedded] != [t["title"] for t in titles]:
        errors.append("title order differs from catalog")
    by_id = {(t.get("media_type"), t["id"]): t for t in titles}
    for e in embedded:
        if e["title"] in FLAGGED_NO_POSTER:
            if e["poster"] is not None:
                errors.append(f"{e['title']}: flagged title has a poster")
        elif isinstance(e["poster"], str) and e["poster"].startswith("data:image"):
            pass  # preserved embedded art (Radio Star, 9-1-1)
        elif e["poster"] != by_id[(e.get("kind"), e["tmdb"])].get("poster"):
            errors.append(f"{e['title']}: poster does not match catalog")
    # No NEW embedded posters may appear, and none may silently drop:
    # the preserved count must equal the count in the current data
    # (0 in the current file — the Dec 10 export swapped the last two
    # embedded posters to TMDB URLs; the old hard-coded "was 2" check
    # refused every rebuild after that).
    n_existing_data = sum(1 for e in current
                          if isinstance(e.get("poster"), str)
                          and e["poster"].startswith("data:image"))
    n_data = sum(1 for e in embedded
                 if isinstance(e["poster"], str) and e["poster"].startswith("data:image"))
    if n_data != n_existing_data:
        errors.append(f"embedded data:image poster count changed: {n_data} (was {n_existing_data})")
    # avail mapping spot-check on every title/country with ads
    for e, t in zip(embedded, titles):
        for cc, offers in (t.get("providers") or {}).items():
            a = e["avail"].get(cc)
            if a is None or a["s"] != merge_stream(offers) \
                    or a["f"] != offers.get("free", []) \
                    or a["r"] != offers.get("rent", []) \
                    or a["b"] != offers.get("buy", []):
                errors.append(f"{e['title']} {cc}: avail mapping wrong")
                break
    for e, t in zip(embedded, titles):
        if bool(t.get("lite")) != bool(e.get("lite")):
            errors.append(f"{e['title']}: lite flag mismatch")
        if t.get("lite") and e["avail"]:
            errors.append(f"{e['title']}: lite title has baked avail")
    for e, t in zip(embedded, titles):
        if t.get("lite") and t.get("providers_extra"):
            if extra.get(e["id"]) != avail_of(t["providers_extra"]):
                errors.append(f"{e['title']}: providers-extra mapping wrong")
        elif e["id"] in extra:
            errors.append(f"{e['title']}: unexpected providers-extra entry")
    for le, e, t in zip(light, embedded, titles):
        if le.get("avail") != {} or "overview" in le:
            errors.append(f"{e['title']}: light entry must carry avail {{}} and no overview")
        hd = heavy_check.get(e["id"])
        if hd is None:
            errors.append(f"{e['title']}: missing heavy entry")
            continue
        if hd.get("overview") != e["overview"]:
            errors.append(f"{e['title']}: heavy overview mismatch")
        if t.get("lite"):
            if "avail" in hd:
                errors.append(f"{e['title']}: lite title has heavy avail")
        elif hd.get("avail") != e["avail"]:
            errors.append(f"{e['title']}: heavy avail mismatch")
        for k, v in le.items():
            if k in ("offers", "heavy", "avail", "fc"):
                continue
            if e.get(k) != v:
                errors.append(f"{e['title']}: light field {k} mismatch")
                break
        src = e["avail"] if not t.get("lite") else extra.get(e["id"], {})
        want = any(any(cell.get(w) for w in ("s", "f", "r", "b"))
                   for cell in src.values())
        if le.get("offers") != want:
            errors.append(f"{e['title']}: offers flag wrong")
        want_fc = sorted(cc for cc, cell in src.items() if cell.get("f"))
        if le.get("fc") != want_fc:
            errors.append(f"{e['title']}: fc list wrong")
        if le.get("heavy") is not True:
            errors.append(f"{e['title']}: heavy flag missing")
    ids = [e["id"] for e in embedded]
    if len(ids) != len(set(ids)):
        dupes = sorted({i for i in ids if ids.count(i) > 1})
        errors.append(f"embedded ids not unique: {dupes[:5]}")
    # Editor's recommend: every curated pick must be embedded with its
    # exact rank, or the homepage's top row would silently lose it.
    if EDITOR_RANK:
        have_ed = {(e.get("kind"), e["tmdb"]) for e in embedded if e.get("ed")}
        missing = sorted(k for k in EDITOR_RANK if k not in have_ed)
        if missing:
            errors.append(f"editor picks missing from catalog: {missing}")
        ranks = sorted(e["ed"] for e in embedded if e.get("ed"))
        if ranks != list(range(1, len(EDITOR_RANK) + 1)):
            errors.append(f"editor ranks wrong: {ranks}")
    if API_URL not in template:
        errors.append("live-server URL missing from template")

    head, tail = template[:block_start], template[block_end:]

    # Date stamps follow the new refresh: every ISO date outside the
    # data block (including the catalog-data.js?v= cache stamp) is
    # replaced, so a date inside an overview is untouched.
    old_dates = sorted(set(re.findall(r"\d{4}-\d{2}-\d{2}", head + tail)))
    for d in old_dates:
        head = head.replace(d, build_date)
        tail = tail.replace(d, build_date)
    out = head + REF_BLOCK + tail
    out = re.sub(r"\d+ titles pulled from TMDB",
                 f"{len(titles)} titles pulled from TMDB", out)
    # Normalize whatever stamp the template currently carries (bare date
    # on first run, date-HHMM afterwards) to this run's stamp.
    out = re.sub(r"catalog-data\.js\?v=[0-9]{4}-[0-9]{2}-[0-9]{2}(?:-[0-9]{4})?",
                 f"catalog-data.js?v={stamp}", out)
    out = re.sub(r'var BUILD_DATE = "[^"]*"',
                 f'var BUILD_DATE = "{stamp}"', out, count=1)

    data_js = "window.WTW_CATALOG = " + json.dumps(
        light, ensure_ascii=False, separators=(",", ":")) + ";\n"

    heavy_js = "window.WTW_CATALOG_HEAVY = " + json.dumps(
        heavy_out, ensure_ascii=False, separators=(",", ":")) + ";\n"
    try:
        rt = json.loads(
            heavy_js[len("window.WTW_CATALOG_HEAVY = "):-2])
        if rt != heavy_out:
            errors.append("catalog-heavy.js does not round-trip")
    except Exception as exc:  # noqa: BLE001
        errors.append(f"catalog-heavy.js unparseable: {exc}")

    providers_js = "window.WTW_PROVIDERS_EXTRA = " + json.dumps(
        extra, ensure_ascii=False, separators=(",", ":")) + ";\n"
    try:
        rt = json.loads(
            providers_js[len("window.WTW_PROVIDERS_EXTRA = "):-2])
        if rt != extra:
            errors.append("catalog-providers.js does not round-trip")
    except Exception as exc:  # noqa: BLE001
        errors.append(f"catalog-providers.js unparseable: {exc}")

    # --- split-wiring checks on the rebuilt shell + data file ---
    if out.count(f"catalog-data.js?v={stamp}") != 2:
        errors.append("shell must reference catalog-data.js?v=<stamp> "
                      "exactly twice (preload + script tag)")
    if out.count(f'var BUILD_DATE = "{stamp}"') != 1:
        errors.append("BUILD_DATE must equal the publish stamp exactly once")
    if "var SERVER_TITLES = [" in out:
        errors.append("shell still embeds the catalog inline")
    if "WTW_CATALOG_MISSING" not in out:
        errors.append("missing-catalog guard missing from shell")
    try:
        roundtrip = json.loads(data_js[len("window.WTW_CATALOG = "):-2])
        if roundtrip != light:
            errors.append("catalog-data.js does not round-trip to the light list")
    except Exception as exc:  # noqa: BLE001
        errors.append(f"catalog-data.js unparseable: {exc}")
    if errors:
        print("REPUBLISH REFUSED — verification failed:")
        for err in errors[:20]:
            print(" -", err)
        sys.exit(1)

    Path(args.data_out).write_text(data_js, encoding="utf-8")
    Path(args.heavy_out).write_text(heavy_js, encoding="utf-8")
    Path(args.providers_out).write_text(providers_js, encoding="utf-8")
    Path(args.out).write_text(out, encoding="utf-8")
    fixed = []
    for name in ("Backrooms", "The Dark Knight Rises",
                 "NPR Tiny Desk Concerts"):
        e = next((x for x in embedded if x["title"] == name), None)
        if e is None:
            continue
        c = by_id.get((e.get("kind"), e["tmdb"]))
        if c is not None and c.get("poster") == e["poster"]:
            fixed.append(name)
    print(f"OK: rebuilt {args.out} + {args.data_out}")
    print(f"  titles: {len(embedded)} (catalog fetched {fetched_at})")
    print(f"  build date stamps: {old_dates} -> {build_date}; cache stamp: {stamp}")
    print(f"  flagged poster-less (unchanged): {sorted(FLAGGED_NO_POSTER)}")
    print(f"  wrong-poster fixes applied: {fixed}")
    print(f"  shell bytes: {len(out.encode())}; data (light) bytes: {len(data_js.encode())}; heavy bytes: {len(heavy_js.encode())}; providers bytes: {len(providers_js.encode())} ({len(extra)} lite titles)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
