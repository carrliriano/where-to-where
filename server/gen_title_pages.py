#!/usr/bin/env python3
"""Generate static SEO pages for Where to Where, from the PUBLISHED
artifacts (pages-app/catalog-data.js and catalog-heavy.js), so the
pages always match what the app itself shows. Output goes to
title-pages/ next to this script. No network access.

Pages generated:
- One page per catalog title with offers, in English
  (title-pages/<id>.html -> /titles/<id>) and in Spanish
  (title-pages/es/<id>.html -> /es/titles/<id>), cross-linked with
  hreflang. Titles with no offers anywhere (theater-only) are skipped,
  matching the app, which hides them.
- One hub page per country with enough catalog coverage
  (title-pages/countries/<code>.html -> /countries/<code>) plus an
  index (title-pages/countries/index.html -> /countries/).
- One hub page per genre with enough catalog coverage
  (title-pages/genres/<slug>.html -> /genres/<slug>) plus an index
  (title-pages/genres/index.html -> /genres/), and a "More like
  this" row of same-genre titles on every title page.
- sitemap.xml covering all of the above, with hreflang alternates on
  the title URLs.

Pages carry the TMDB attribution verbatim and a CTA into the app.
build() returns {public_path: sha256} for every generated page.
"""
import hashlib
import html
import json
import re
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
PAGES = HERE / "pages-app"
OUT = HERE / "title-pages"
BASE = "https://wheretowhere.org"
HUB_MIN_TITLES = 8

# TMDB genre ids -> English names (movie + TV sets unioned).
GENRES = {
    28: "Action", 12: "Adventure", 16: "Animation", 35: "Comedy",
    80: "Crime", 99: "Documentary", 18: "Drama", 10751: "Family",
    14: "Fantasy", 36: "History", 27: "Horror", 10402: "Music",
    9648: "Mystery", 10749: "Romance", 878: "Science Fiction",
    10770: "TV Movie", 53: "Thriller", 10752: "War", 37: "Western",
    10759: "Action & Adventure", 10762: "Kids", 10763: "News",
    10764: "Reality", 10765: "Sci-Fi & Fantasy", 10766: "Soap",
    10767: "Talk", 10768: "War & Politics",
}


def genre_slug(name):
    return re.sub(r"[^a-z0-9]+", "-", name.lower().replace("&", "and")).strip("-")

# Service search URLs, mirroring SVC_SEARCH in the app template
# (only services whose public search URL was verified to resolve).
SVC_SEARCH = {
    "Netflix": "https://www.netflix.com/search?q={q}",
    "Prime Video": "https://www.primevideo.com/search?phrase={q}",
    "Amazon Video": "https://www.amazon.com/s?k={q}&i=instant-video",
    "Hulu": "https://www.hulu.com/search?q={q}",
    "Apple TV+": "https://tv.apple.com/search?term={q}",
    "Apple TV Store": "https://tv.apple.com/search?term={q}",
    "YouTube": "https://www.youtube.com/results?search_query={q}",
    "Paramount+": "https://www.paramountplus.com/search/?query={q}",
    "Crunchyroll": "https://www.crunchyroll.com/search?q={q}",
    "MUBI": "https://mubi.com/search?q={q}",
}
DISPLAY = {
    "Apple": "Apple TV Store",
    "Apple TV": "Apple TV+",
    "Amazon": "Amazon Video",
    "Netflix w/ Ads": "Netflix (with ads)",
    "Prime w/ Ads": "Prime Video (with ads)",
}


def svc_family(name):
    n = DISPLAY.get(name, name).strip()
    n = re.sub(r" \((via|with) [^)]+\)$", "", n)
    n2 = re.sub(r" (Amazon Channel|Apple TV channel|Roku Premium Channel|Roku Channel)$", "", n)
    if n2 and n2 != "The":
        n = n2
    n = re.sub(r" (Standard with Ads|Basic with Ads|Premium with Ads|with Ads|with ads)$", "", n)
    n = re.sub(r" (Premium|Essential)$", "", n)
    return n


def svc_html(name, title):
    esc = html.escape(name)
    tpl = SVC_SEARCH.get(svc_family(name))
    if not tpl:
        return esc
    from urllib.parse import quote
    return '<a href="%s">%s</a>' % (html.escape(tpl.replace("{q}", quote(title)), quote=True), esc)


def load_js_var(path, var):
    text = path.read_text(encoding="utf-8")
    i = text.index(var)
    return json.loads(text[text.index("=", i) + 1:].strip().rstrip(";"))


def country_names():
    text = (PAGES / "index.html").read_text(encoding="utf-8")
    m = re.search(r"var COUNTRY_NAMES = (\{.*?\});", text, re.S)
    return json.loads(m.group(1))


def fam_list(names):
    out = []
    for n in names:
        f = svc_family(n)
        if f not in out:
            out.append(f)
    return out


def join_list(items, lang, cap=3):
    items = list(items)
    if lang == "es":
        if len(items) > cap:
            return ", ".join(items[:cap]) + " y más"
        if len(items) > 1:
            return ", ".join(items[:-1]) + " y " + items[-1]
        return items[0] if items else ""
    if len(items) > cap:
        return ", ".join(items[:cap]) + " and more"
    if len(items) > 1:
        return ", ".join(items[:-1]) + " and " + items[-1]
    return items[0] if items else ""


def join_clauses(clauses, lang):
    if not clauses:
        return ""
    if len(clauses) == 1:
        return clauses[0]
    last = clauses[-1]
    if lang == "es":
        return ", ".join(clauses[:-1]) + " y " + last
    return ", ".join(clauses[:-1]) + " and " + last


CSS = """
  body { margin:0; background:#150f24; color:#f6f2ff; font-family:"Bricolage Grotesque",system-ui,-apple-system,"Segoe UI",sans-serif; }
  .wrap { max-width:760px; margin:0 auto; padding:20px 16px 48px; }
  a { color:#b79cff; }
  .brand { font-weight:700; font-size:18px; text-decoration:none; color:#f6f2ff; }
  .brand span { color:#b79cff; }
  .hero { display:flex; gap:16px; margin:22px 0 6px; align-items:flex-start; }
  .hero img { width:110px; border-radius:10px; }
  h1 { font-size:26px; line-height:1.15; margin:2px 0 6px; }
  .k { color:#a89ec7; font-size:14px; margin:0 0 8px; }
  .ov { color:#ddd5f5; font-size:15px; line-height:1.55; }
  .cta { display:inline-block; margin:14px 0 6px; background:#6a4fd0; color:#fff; text-decoration:none; font-weight:600; padding:11px 18px; border-radius:999px; }
  .stats { color:#a89ec7; font-size:14px; margin:10px 0 0; }
  .sum { color:#ddd5f5; font-size:15px; line-height:1.55; margin:12px 0 0; }
  h2 { font-size:13px; text-transform:uppercase; letter-spacing:.02em; color:#a89ec7; margin:22px 0 6px; }
  .row { display:flex; gap:12px; padding:8px 0; border-top:.5px solid #3a2f5c; }
  .cname { flex:0 0 128px; font-weight:600; font-size:14px; }
  .cname a { color:#f6f2ff; text-decoration:none; }
  .cname a:hover { text-decoration:underline; }
  .cvals { font-size:14px; line-height:1.5; color:#ddd5f5; }
  .cvals b { color:#f6f2ff; }
  .cvals a { color:#f6f2ff; text-decoration:underline dotted; text-underline-offset:2px; }
  .foot { color:#a89ec7; font-size:13px; line-height:1.55; margin-top:28px; }
  .grid { display:flex; flex-wrap:wrap; gap:12px; margin:8px 0 4px; }
  .tile { width:104px; text-decoration:none; color:#f6f2ff; }
  .tile img { width:104px; height:156px; object-fit:cover; border-radius:8px; display:block; background:#241a3f; }
  .tile .ph { width:104px; height:156px; border-radius:8px; background:#241a3f; display:flex; align-items:center; justify-content:center; text-align:center; padding:6px; box-sizing:border-box; }
  .tile span { display:block; font-size:12px; line-height:1.3; margin-top:5px; color:#ddd5f5; }
"""

PAGE = """<!DOCTYPE html>
<html lang="{lang}">
<head>
<link rel="preconnect" href="https://image.tmdb.org">
<script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=ca-pub-5580238417495579" crossorigin="anonymous"></script>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>{title_tag}</title>
<meta name="description" content="{meta_desc}" />
<link rel="canonical" href="{canonical}" />
{alternates}<meta property="og:type" content="website" />
<meta property="og:title" content="{title_tag}" />
<meta property="og:description" content="{meta_desc}" />
{og_image}{twitter}<link rel="icon" type="image/png" sizes="32x32" href="/wtw-icon-32.png" />
<script type="application/ld+json">{jsonld}</script>
<style>{css}</style>
</head>
<body>
<div class="wrap">
  <a class="brand" href="/">where to <span>where</span></a>
  <div class="hero">
    {poster}
    <div>
      <h1>{h1}</h1>
      <p class="k">{kind_label} &middot; {year}{rating}</p>
      {genres_line}
      <p class="ov">{overview}</p>
      <a class="cta" href="/?t={tid}">{cta_label}</a>
      <p class="stats">{stats}</p>
      <p class="sum">{summary}</p>
    </div>
  </div>
  <h2>{h2}</h2>
  {rows}
  {related}
  <p class="foot">{foot}</p>
  <p class="foot"><a href="/">{foot_link_label}</a> &middot; {lang_switch} &middot; <a href="/about">{about_label}</a> &middot; <a href="/guides/">{guides_label}</a> &middot; <a href="/genres/">{genres_label}</a></p>
</div>
</body>
</html>
"""

HUB = """<!DOCTYPE html>
<html lang="en">
<head>
<link rel="preconnect" href="https://image.tmdb.org">
<script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=ca-pub-5580238417495579" crossorigin="anonymous"></script>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>{title_tag}</title>
<meta name="description" content="{meta_desc}" />
<link rel="canonical" href="{canonical}" />
<meta property="og:type" content="website" />
<meta property="og:title" content="{title_tag}" />
<meta property="og:description" content="{meta_desc}" />
<meta name="twitter:card" content="summary" />
<meta name="twitter:title" content="{title_tag}" />
<meta name="twitter:description" content="{meta_desc}" />
<link rel="icon" type="image/png" sizes="32x32" href="/wtw-icon-32.png" />
<style>{css}</style>
</head>
<body>
<div class="wrap">
  <a class="brand" href="/">where to <span>where</span></a>
  <h1 style="margin-top:22px">{h1}</h1>
  <p class="sum">{intro}</p>
  <a class="cta" href="/">Open in Where to Where</a>
  {sections}
  <p class="foot">Availability checked {checked}. Watch-provider data by JustWatch (via TMDB). This product uses the TMDB API but is not endorsed or certified by TMDB. Streaming line-ups change often — the live app re-checks on demand.</p>
  <p class="foot"><a href="/countries/">All countries</a> &middot; <a href="/genres/">All genres</a> &middot; <a href="/">Search any title in Where to Where</a> &middot; <a href="/about">About</a> &middot; <a href="/guides/">Guides</a></p>
</div>
</body>
</html>
"""


STR = {
    "en": {
        "h1": "Where to watch %s",
        "kind_movie": "Movie", "kind_tv": "TV show",
        "cta": "Open in Where to Where",
        "h2": "Every country, every way",
        "foot_link": "Search any other title in Where to Where", "about_label": "About", "guides_label": "Guides",
        "related": "More like this", "genres_label": "Genres",
        "way_s": "Stream", "way_f": "Free", "way_r": "Rent", "way_b": "Buy",
        "title_tag": "Where to watch %s (%s) — by country | Where to Where",
        "meta_desc": "Where to watch %s (%s) in every country: streaming on %s and more. Full stream, free, rent and buy listings by country, checked daily.",
        "foot": "Availability checked %s. Watch-provider data by JustWatch (via TMDB). This product uses the TMDB API but is not endorsed or certified by TMDB. Streaming line-ups change often — the live app re-checks on demand.",
        "lang_switch_label": "Ver esta página en español",
    },
    "es": {
        "h1": "Dónde ver %s",
        "kind_movie": "Película", "kind_tv": "Serie",
        "cta": "Abrir en Where to Where",
        "h2": "Todos los países, todas las formas",
        "foot_link": "Busca cualquier otro título en Where to Where", "about_label": "Acerca de", "guides_label": "Guías",
        "related": "Títulos similares", "genres_label": "Géneros",
        "way_s": "Streaming", "way_f": "Gratis", "way_r": "Alquiler", "way_b": "Compra",
        "title_tag": "Dónde ver %s (%s) — por país | Where to Where",
        "meta_desc": "Dónde ver %s (%s) en cada país: streaming en %s y más. Listas completas de streaming, gratis, alquiler y compra por país, actualizadas a diario.",
        "foot": "Disponibilidad comprobada el %s. Datos de proveedores de JustWatch (vía TMDB). Este producto usa la API de TMDB pero no está avalado ni certificado por TMDB. Los catálogos cambian a menudo: la app en vivo lo vuelve a comprobar al momento.",
        "lang_switch_label": "See this page in English",
    },
}


def summary_for(lang, title, year, codes, avail, names_l):
    stream_c = sum(1 for c in codes if (avail[c].get("s") or []))
    free_c = sum(1 for c in codes if (avail[c].get("f") or []))
    rent_c = sum(1 for c in codes if (avail[c].get("r") or []))
    buy_c = sum(1 for c in codes if (avail[c].get("b") or []))
    fam_countries = {}
    for c in codes:
        for f in fam_list(avail[c].get("s") or []):
            fam_countries.setdefault(f, set()).add(c)
    top_fams = sorted(fam_countries.items(), key=lambda kv: (-len(kv[1]), kv[0]))[:3]
    top_fams = [kv for kv in top_fams if len(kv[1]) >= 2]
    free_pairs = []
    for c in codes:
        fams = fam_list(avail[c].get("f") or [])
        if fams:
            free_pairs.append((names_l.get(c, c), fams[0]))
    ppv = [c for c in codes
           if (avail[c].get("r") or avail[c].get("b")) and not (avail[c].get("s") or avail[c].get("f"))]
    us = avail.get("US")
    if lang == "es":
        clauses = []
        if stream_c: clauses.append("streaming en %d" % stream_c)
        if free_c: clauses.append("gratis en %d" % free_c)
        if rent_c: clauses.append("alquiler en %d" % rent_c)
        if buy_c: clauses.append("compra en %d" % buy_c)
        s = "%s (%s) está disponible en %d países: %s." % (
            title, year, len(codes), join_clauses(clauses, "es") or "incluido")
        if top_fams:
            s += " Las plataformas con mayor alcance: " + ", ".join(
                "%s (streaming en %d %s)" % (f, len(cs), "país" if len(cs) == 1 else "países")
                for f, cs in top_fams) + "."
        if free_pairs:
            shown = free_pairs[:3]
            s += " Se puede ver gratis en %s%s." % (
                ", ".join("%s en %s" % p for p in shown),
                (" y %d países más" % (len(free_pairs) - 3)) if len(free_pairs) > 3 else "")
        if ppv:
            if len(ppv) <= 3:
                ppv_names = [names_l.get(c, c) for c in ppv]
                s += " En %s solo está disponible para alquilar o comprar, sin streaming ni opción gratuita." % join_clauses(ppv_names, "es")
            else:
                s += " En %d países solo está disponible para alquilar o comprar, sin streaming ni opción gratuita." % len(ppv)
        if us:
            bits = []
            if us.get("s"): bits.append("streaming en " + join_list(fam_list(us["s"]), "es"))
            if us.get("f"): bits.append("gratis en " + join_list(fam_list(us["f"]), "es"))
            if us.get("r"): bits.append("alquiler en " + join_list(fam_list(us["r"]), "es"))
            if us.get("b"): bits.append("compra en " + join_list(fam_list(us["b"]), "es"))
            if bits:
                s += " En Estados Unidos: " + "; ".join(bits) + "."
        stats = "%d países listados &middot; streaming en %d" % (len(codes), stream_c)
        if free_c:
            stats += " &middot; gratis en %d" % free_c
        return s, stats
    clauses = []
    if stream_c: clauses.append("streaming in %d" % stream_c)
    if free_c: clauses.append("free in %d" % free_c)
    if rent_c: clauses.append("to rent in %d" % rent_c)
    if buy_c: clauses.append("to buy in %d" % buy_c)
    s = "%s (%s) is available in %d countries: %s." % (
        title, year, len(codes), join_clauses(clauses, "en") or "listed")
    if top_fams:
        s += " The widest reach is on " + ", ".join(
            "%s (streaming in %d countries)" % (f, len(cs)) for f, cs in top_fams) + "."
    if free_pairs:
        shown = free_pairs[:3]
        s += " You can watch it free in %s%s." % (
            ", ".join("%s on %s" % p for p in shown),
            (" and %d more countries" % (len(free_pairs) - 3)) if len(free_pairs) > 3 else "")
    if ppv:
        if len(ppv) <= 3:
            ppv_names = [names_l.get(c, c) for c in ppv]
            s += " In %s, it is pay-per-view only — rent or buy, with no streaming or free option." % join_clauses(ppv_names, "en")
        else:
            s += " In %d countries it is pay-per-view only — rent or buy, with no streaming or free option." % len(ppv)
    if us:
        bits = []
        if us.get("s"): bits.append("streams on " + join_list(fam_list(us["s"]), "en"))
        if us.get("f"): bits.append("is free on " + join_list(fam_list(us["f"]), "en"))
        if us.get("r"): bits.append("rents on " + join_list(fam_list(us["r"]), "en"))
        if us.get("b"): bits.append("can be bought on " + join_list(fam_list(us["b"]), "en"))
        if bits:
            s += " In the United States, it " + "; ".join(bits) + "."
    stats = "%d countries listed &middot; streams in %d" % (len(codes), stream_c)
    if free_c:
        stats += " &middot; free in %d" % free_c
    return s, stats


def rows_for(lang, codes, avail, names_l, hub_codes):
    L = STR[lang]
    rows = []
    for c in codes:
        cell = avail[c]
        lines = []
        if cell.get("s"):
            lines.append("<b>%s:</b> " % L["way_s"] + ", ".join(svc_html(n, _TITLES_REF[0]) for n in cell["s"]))
        rb = []
        if cell.get("r"):
            rb.append("%s: " % L["way_r"] + ", ".join(svc_html(n, _TITLES_REF[0]) for n in cell["r"]))
        if cell.get("b"):
            rb.append("%s: " % L["way_b"] + ", ".join(svc_html(n, _TITLES_REF[0]) for n in cell["b"]))
        if rb:
            lines.append(" &middot; ".join(rb))
        if cell.get("f"):
            lines.append("<b>%s:</b> " % L["way_f"] + ", ".join(svc_html(n, _TITLES_REF[0]) for n in cell["f"]))
        if not lines:
            continue
        cname = html.escape(names_l.get(c, c))
        if c.lower() in hub_codes:
            cname = '<a href="/countries/%s">%s</a>' % (c.lower(), cname)
        rows.append('<div class="row"><span class="cname">%s</span><span class="cvals">%s</span></div>'
                    % (cname, "<br />".join(lines)))
    return rows


_TITLES_REF = [""]


def build():
    light = load_js_var(PAGES / "catalog-data.js", "WTW_CATALOG")
    heavy_root = load_js_var(PAGES / "catalog-heavy.js", "WTW_CATALOG_HEAVY")
    if "t" in heavy_root:
        svc = heavy_root.get("d") or []
        heavy = {}
        for _tid, _e in (heavy_root.get("t") or {}).items():
            _dec = {"overview": _e.get("overview")}
            if "avail" in _e:
                _dec["avail"] = {
                    cc: {w: [svc[i] for i in idxs] for w, idxs in cell.items()}
                    for cc, cell in _e["avail"].items()
                }
            heavy[_tid] = _dec
    else:
        heavy = heavy_root
    names_en = country_names()
    names_es = {}
    es_names_path = HERE / "es-country-names.json"
    if es_names_path.exists():
        names_es = json.loads(es_names_path.read_text(encoding="utf-8"))
    cat = json.loads((HERE / "data" / "catalog.json").read_text(encoding="utf-8"))
    checked = str(cat.get("fetched_at", ""))[:10] or date.today().isoformat()

    # Country coverage across the offer-bearing catalog (for hubs).
    coverage = {}
    title_by_id = {}
    for t in light:
        if not t.get("offers"):
            continue
        avail = (heavy.get(t["id"]) or {}).get("avail") or {}
        if not avail:
            continue
        title_by_id[t["id"]] = (t, avail)
        for c, cell in avail.items():
            if (cell.get("s") or cell.get("f")):
                coverage.setdefault(c, []).append(t["id"])
    hub_codes = {c.lower() for c, ids in coverage.items() if len(ids) >= HUB_MIN_TITLES}

    OUT.mkdir(exist_ok=True)
    (OUT / "es").mkdir(exist_ok=True)
    (OUT / "countries").mkdir(exist_ok=True)
    (OUT / "genres").mkdir(exist_ok=True)
    made = {}

    # Genre coverage across the offer-bearing catalog (for hubs and
    # for the genre links on title pages).
    genre_map = {}
    for _tid2, (_t2, _a2) in title_by_id.items():
        for _g in (_t2.get("g") or []):
            if _g in GENRES:
                genre_map.setdefault(_g, []).append(_tid2)
    hub_genres = {g for g, ids in genre_map.items() if len(ids) >= HUB_MIN_TITLES}

    def tile_html_for(t, prefix=""):
        p = t.get("poster")
        img = ('<img src="%s" alt="%s poster" loading="lazy" />' % (html.escape(p, quote=True), html.escape(t["title"], quote=True))) if p else \
              ('<div class="ph">%s</div>' % html.escape(t["title"]))
        return '<a class="tile" href="/%stitles/%s">%s<span>%s (%s)</span></a>' % (
            prefix, html.escape(t["id"], quote=True), img, html.escape(t["title"]), html.escape(str(t.get("year") or "")))

    light_index = {t["id"]: i for i, t in enumerate(light)}

    def related_for(tid, t):
        gs = set(t.get("g") or [])
        if not gs:
            return []
        scored = []
        for oid, (ot, oavail) in title_by_id.items():
            if oid == tid:
                continue
            shared = len(gs & set(ot.get("g") or []))
            # Unreleased / barely-rated titles (the trending head is
            # full of next year's) make poor recommendations.
            if shared and (ot.get("rating") or 0) >= 5.5:
                # Within a shared-genre tier, the catalog's own order
                # (trending, then popular, then the rest) is the
                # popularity signal; Editor's picks float to the top
                # of their tier. Raw TMDB rating alone ranks obscure
                # small-vote titles first, so it is not used here.
                scored.append((-shared, light_index.get(oid, 9999) - (300 if ot.get("ed") else 0), ot["title"], oid))
        scored.sort()
        return [title_by_id[oid][0] for _s, _p, _n, oid in scored[:8]]

    for tid, (t, avail) in title_by_id.items():
        title = t["title"]
        year = t.get("year") or ""
        _TITLES_REF[0] = title
        codes = sorted(avail, key=lambda c: names_en.get(c, c))
        top_services = []
        for c in codes:
            for n in (avail[c].get("s") or []):
                fam = svc_family(n)
                if fam not in top_services:
                    top_services.append(fam)
        poster = t.get("poster")
        jsonld = json.dumps({
            "@context": "https://schema.org",
            "@type": "Movie" if t["kind"] == "movie" else "TVSeries",
            "name": title,
            "datePublished": str(year),
            "image": poster,
            "description": (heavy.get(tid, {}).get("overview") or "")[:300],
        }, ensure_ascii=False)
        en_url = "%s/titles/%s" % (BASE, tid)
        es_url = "%s/es/titles/%s" % (BASE, tid)
        alternates = (
            '<link rel="alternate" hreflang="en" href="%s" />\n'
            '<link rel="alternate" hreflang="es" href="%s" />\n'
            '<link rel="alternate" hreflang="x-default" href="%s" />\n' % (en_url, es_url, en_url))
        for lang, names_l, url, other_url in (
                ("en", names_en, en_url, es_url), ("es", names_es, es_url, en_url)):
            L = STR[lang]
            summary, stats = summary_for(lang, title, year, codes, avail, names_l)
            meta_desc = L["meta_desc"] % (title, year, ", ".join(top_services[:3]) or ("major services" if lang == "en" else "las principales plataformas"))
            twitter = ""
            if poster:
                twitter = ('<meta name="twitter:card" content="summary_large_image" />\n'
                           '<meta name="twitter:title" content="%s" />\n'
                           '<meta name="twitter:description" content="%s" />\n'
                           '<meta name="twitter:image" content="%s" />\n'
                           % (html.escape(L["title_tag"] % (title, year), quote=True),
                              html.escape(meta_desc, quote=True), html.escape(poster, quote=True)))
            g_links = ['<a href="/genres/%s">%s</a>' % (genre_slug(GENRES[g]), GENRES[g])
                       for g in (t.get("g") or []) if g in hub_genres]
            genres_line = ('<p class="k">%s: %s</p>' % (L["genres_label"], " &middot; ".join(g_links))) if g_links else ""
            rel = related_for(tid, t)
            related_html = ('<h2>%s</h2><div class="grid">%s</div>' % (
                L["related"], "".join(tile_html_for(rt, "" if lang == "en" else "es/") for rt in rel))) if rel else ""
            page = PAGE.format(
                lang=lang,
                title_tag=html.escape(L["title_tag"] % (title, year), quote=True),
                meta_desc=html.escape(meta_desc, quote=True),
                canonical=url,
                alternates=alternates,
                og_image=('<meta property="og:image" content="%s" />\n' % html.escape(poster, quote=True)) if poster else "",
                twitter=twitter,
                jsonld=jsonld,
                css=CSS,
                poster=('<img src="%s" alt="%s poster" />' % (html.escape(poster, quote=True), html.escape(title, quote=True))) if poster else "",
                h1=html.escape(L["h1"] % title),
                kind_label=L["kind_movie"] if t["kind"] == "movie" else L["kind_tv"],
                year=html.escape(str(year)),
                rating=(" &middot; &#9733; %.1f on TMDB" % float(t["rating"])) if t.get("rating") else "",
                overview=html.escape(heavy.get(tid, {}).get("overview") or ""),
                tid=html.escape(tid, quote=True),
                cta_label=L["cta"],
                stats=stats,
                summary=html.escape(summary),
                h2=L["h2"],
                rows="\n  ".join(rows_for(lang, codes, avail, names_l, hub_codes)),
                genres_line=genres_line,
                related=related_html,
                foot=html.escape(L["foot"] % checked),
                foot_link_label=L["foot_link"], about_label=L["about_label"], guides_label=L["guides_label"], genres_label=L["genres_label"],
                lang_switch='<a href="%s">%s</a>' % (other_url, L["lang_switch_label"]),
            )
            if lang == "en":
                path = OUT / ("%s.html" % tid)
                made["titles/" + tid] = hashlib.sha256(page.encode("utf-8")).hexdigest()
            else:
                path = OUT / "es" / ("%s.html" % tid)
                made["es/titles/" + tid] = hashlib.sha256(page.encode("utf-8")).hexdigest()
            path.write_text(page, encoding="utf-8")

    # ---- Country hubs ----
    hub_entries = []
    light_by_id = {t["id"]: t for t in light}
    for code in sorted(coverage, key=lambda c: names_en.get(c, c)):
        ids = coverage[code]
        if len(ids) < HUB_MIN_TITLES:
            continue
        cname = names_en.get(code, code)
        free_ids = [i for i in ids if (title_by_id[i][1].get(code, {}).get("f") or [])]
        stream_ids = [i for i in ids if (title_by_id[i][1].get(code, {}).get("s") or [])]
        svc_counts = {}
        for i in ids:
            for f in fam_list(title_by_id[i][1].get(code, {}).get("s") or []):
                svc_counts[f] = svc_counts.get(f, 0) + 1
        top_svcs = sorted(svc_counts.items(), key=lambda kv: (-kv[1], kv[0]))[:8]
        intro = ("Where to watch in %s: %d catalog titles stream here, %d of them free. "
                 "The biggest services are %s."
                 % (cname, len(stream_ids), len(free_ids),
                    ", ".join("%s (%d titles)" % kv for kv in top_svcs[:3]) or "—"))
        def _ncountries(i):
            return sum(1 for cell in title_by_id[i][1].values()
                       if (cell.get("s") or cell.get("f") or cell.get("r") or cell.get("b")))
        rare = sorted((i for i in ids if _ncountries(i) <= 5), key=lambda i: -(light_by_id[i].get("rating") or 0))[:2]
        if rare:
            intro += (" Some titles here are hard to find anywhere else: %s stream in "
                      "five or fewer countries." % ", ".join(title_by_id[i][0]["title"] for i in rare))
        if free_ids:
            intro += " Free picks include %s." % ", ".join(light_by_id[i]["title"] for i in free_ids[:2])
        intro += (" Every listing is checked daily, and the full country-by-country "
                  "table for each title is one tap away.")
        sections = ""
        if free_ids:
            sections += '<h2>Free in %s</h2><div class="grid">%s</div>' % (
                html.escape(cname), "".join(tile_html_for(light_by_id[i]) for i in free_ids[:24]))
        if stream_ids:
            sections += '<h2>Streaming in %s</h2><div class="grid">%s</div>' % (
                html.escape(cname), "".join(tile_html_for(light_by_id[i]) for i in stream_ids[:24]))
        if top_svcs:
            sections += '<h2>Top services in %s</h2><p class="sum">%s</p>' % (
                html.escape(cname), " &middot; ".join("%s: %d titles" % kv for kv in top_svcs))
        page = HUB.format(
            title_tag=html.escape("Where to watch in %s — free & streaming | Where to Where" % cname, quote=True),
            meta_desc=html.escape("What to watch in %s: %d titles streaming, %d free. Top services, free picks and full by-country listings, checked daily." % (cname, len(stream_ids), len(free_ids)), quote=True),
            canonical="%s/countries/%s" % (BASE, code.lower()),
            css=CSS,
            h1=html.escape("Where to watch in %s" % cname),
            intro=html.escape(intro),
            sections=sections,
            checked=html.escape(checked),
        )
        (OUT / "countries" / ("%s.html" % code.lower())).write_text(page, encoding="utf-8")
        made["countries/" + code.lower()] = hashlib.sha256(page.encode("utf-8")).hexdigest()
        hub_entries.append((code, cname, len(ids), len(free_ids)))
    if hub_entries:
        items = "".join(
            '<div class="row"><span class="cname"><a href="/countries/%s">%s</a></span>'
            '<span class="cvals">%d titles streaming or free &middot; %d free</span></div>'
            % (code.lower(), html.escape(cname), n, nf) for code, cname, n, nf in hub_entries)
        page = HUB.format(
            title_tag="Where to watch by country | Where to Where",
            meta_desc="Pick a country to see what streams there and what is free there, from the Where to Where catalog — checked daily.",
            canonical="%s/countries/" % BASE,
            css=CSS,
            h1="Where to watch, by country",
            intro="Every country with solid catalog coverage gets its own page: what streams there, what is free there, and the services that carry the most titles.",
            sections=items,
            checked=html.escape(checked),
        )
        (OUT / "countries" / "index.html").write_text(page, encoding="utf-8")
        made["countries"] = hashlib.sha256(page.encode("utf-8")).hexdigest()

    # ---- Genre hubs ----
    genre_entries = []
    for g in sorted(genre_map, key=lambda gg: GENRES[gg]):
        ids = genre_map[g]
        if len(ids) < HUB_MIN_TITLES:
            continue
        gname = GENRES[g]
        slug = genre_slug(gname)
        by_rating = sorted(ids, key=lambda i: -(light_by_id[i].get("rating") or 0))
        free_ids = [i for i in by_rating
                    if any((cell.get("f") or []) for cell in title_by_id[i][1].values())]
        n_movies = sum(1 for i in ids if light_by_id[i]["kind"] == "movie")
        intro = ("%s on Where to Where: %d catalog titles — %d movies and %d TV shows — "
                 "each with a full country-by-country table of where to stream, rent, buy "
                 "or watch free. %d of them are free somewhere right now."
                 % (gname, len(ids), n_movies, len(ids) - n_movies, len(free_ids)))
        sections = '<h2>Highest rated</h2><div class="grid">%s</div>' % (
            "".join(tile_html_for(light_by_id[i]) for i in by_rating[:24]))
        if free_ids:
            sections += '<h2>Free somewhere</h2><div class="grid">%s</div>' % (
                "".join(tile_html_for(light_by_id[i]) for i in free_ids[:24]))
        page = HUB.format(
            title_tag=html.escape("Where to watch %s — movies & TV by country | Where to Where" % gname, quote=True),
            meta_desc=html.escape("%s: %d titles in the catalog with full stream, free, rent and buy listings by country — %d free somewhere. Checked daily." % (gname, len(ids), len(free_ids)), quote=True),
            canonical="%s/genres/%s" % (BASE, slug),
            css=CSS,
            h1=html.escape("%s — where to watch" % gname),
            intro=html.escape(intro),
            sections=sections,
            checked=html.escape(checked),
        )
        (OUT / "genres" / ("%s.html" % slug)).write_text(page, encoding="utf-8")
        made["genres/" + slug] = hashlib.sha256(page.encode("utf-8")).hexdigest()
        genre_entries.append((slug, gname, len(ids), len(free_ids)))
    if genre_entries:
        items = "".join(
            '<div class="row"><span class="cname"><a href="/genres/%s">%s</a></span>'
            '<span class="cvals">%d titles in the catalog &middot; %d free somewhere</span></div>'
            % (slug, html.escape(gname), n, nf) for slug, gname, n, nf in genre_entries)
        page = HUB.format(
            title_tag="Where to watch by genre | Where to Where",
            meta_desc="Pick a genre to browse the Where to Where catalog: what streams where, and what is free where — checked daily.",
            canonical="%s/genres/" % BASE,
            css=CSS,
            h1="Where to watch, by genre",
            intro="Every genre with solid catalog coverage gets its own page: the highest-rated titles and the ones that are free somewhere, each with its full country-by-country table one tap away.",
            sections=items,
            checked=html.escape(checked),
        )
        (OUT / "genres" / "index.html").write_text(page, encoding="utf-8")
        made["genres"] = hashlib.sha256(page.encode("utf-8")).hexdigest()

    today = date.today().isoformat()
    sitemap = ['<?xml version="1.0" encoding="UTF-8"?>',
               '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:xhtml="http://www.w3.org/1999/xhtml">']
    sitemap.append("  <url><loc>%s/</loc><lastmod>%s</lastmod><changefreq>daily</changefreq></url>" % (BASE, today))
    sitemap.append("  <url><loc>%s/about</loc><lastmod>%s</lastmod><changefreq>monthly</changefreq></url>" % (BASE, today))
    guides_dir = HERE / "root-files" / "guides"
    if guides_dir.exists():
        sitemap.append("  <url><loc>%s/guides/</loc><lastmod>%s</lastmod><changefreq>monthly</changefreq></url>" % (BASE, today))
        for gf in sorted(guides_dir.glob("*.html")):
            if gf.stem != "index":
                sitemap.append("  <url><loc>%s/guides/%s</loc><lastmod>%s</lastmod><changefreq>monthly</changefreq></url>" % (BASE, gf.stem, today))
    for tid in sorted(title_by_id):
        en_url = "%s/titles/%s" % (BASE, tid)
        es_url = "%s/es/titles/%s" % (BASE, tid)
        for u in (en_url, es_url):
            sitemap.append("  <url><loc>%s</loc><lastmod>%s</lastmod><changefreq>daily</changefreq>"
                           '<xhtml:link rel="alternate" hreflang="en" href="%s"/>'
                           '<xhtml:link rel="alternate" hreflang="es" href="%s"/>'
                           '<xhtml:link rel="alternate" hreflang="x-default" href="%s"/></url>'
                           % (u, today, en_url, es_url, en_url))
    for p in sorted(k for k in made if k.startswith("countries")):
        loc = "%s/countries/" % BASE if p == "countries" else "%s/%s" % (BASE, p)
        sitemap.append("  <url><loc>%s</loc><lastmod>%s</lastmod><changefreq>daily</changefreq></url>" % (loc, today))
    for p in sorted(k for k in made if k.startswith("genres")):
        loc = "%s/genres/" % BASE if p == "genres" else "%s/%s" % (BASE, p)
        sitemap.append("  <url><loc>%s</loc><lastmod>%s</lastmod><changefreq>weekly</changefreq></url>" % (loc, today))
    sitemap.append("</urlset>")
    (OUT / "sitemap.xml").write_text("\n".join(sitemap) + "\n", encoding="utf-8")
    (OUT / "manifest.json").write_text(json.dumps(made, indent=1, sort_keys=True), encoding="utf-8")
    print("generated %d pages + sitemap" % len(made))
    return made


if __name__ == "__main__":
    build()
