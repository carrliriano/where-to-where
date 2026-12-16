#!/usr/bin/env python3
"""Generate one static SEO page per catalog title ("Where to watch X,
by country") plus a sitemap covering the app and every title page.

Inputs are the PUBLISHED artifacts (pages-app/catalog-data.js and
catalog-heavy.js), so the pages always match what the app itself shows.
Output goes to title-pages/ next to this script. No network access.

Titles with no offers anywhere (theater-only) are skipped, matching the
app, which hides them. Pages carry the TMDB attribution verbatim and a
CTA into the app's share link for that title.
"""
import hashlib
import html
import json
import re
import sys
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
PAGES = HERE / "pages-app"
OUT = HERE / "title-pages"
BASE = "https://wheretowhere.org"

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


PAGE = """<!DOCTYPE html>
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
{og_image}<link rel="icon" type="image/png" sizes="32x32" href="../wtw-icon-32.png" />
<script type="application/ld+json">{jsonld}</script>
<style>
  body {{ margin:0; background:#150f24; color:#f6f2ff; font-family:"Bricolage Grotesque",system-ui,-apple-system,"Segoe UI",sans-serif; }}
  .wrap {{ max-width:760px; margin:0 auto; padding:20px 16px 48px; }}
  a {{ color:#b79cff; }}
  .brand {{ font-weight:700; font-size:18px; text-decoration:none; color:#f6f2ff; }}
  .brand span {{ color:#b79cff; }}
  .hero {{ display:flex; gap:16px; margin:22px 0 6px; align-items:flex-start; }}
  .hero img {{ width:110px; border-radius:10px; }}
  h1 {{ font-size:26px; line-height:1.15; margin:2px 0 6px; }}
  .k {{ color:#a89ec7; font-size:14px; margin:0 0 8px; }}
  .ov {{ color:#ddd5f5; font-size:15px; line-height:1.55; }}
  .cta {{ display:inline-block; margin:14px 0 6px; background:#6a4fd0; color:#fff; text-decoration:none; font-weight:600; padding:11px 18px; border-radius:999px; }}
  .stats {{ color:#a89ec7; font-size:14px; margin:10px 0 0; }}
  .sum {{ color:#ddd5f5; font-size:15px; line-height:1.55; margin:12px 0 0; }}
  h2 {{ font-size:13px; text-transform:uppercase; letter-spacing:.02em; color:#a89ec7; margin:22px 0 6px; }}
  .row {{ display:flex; gap:12px; padding:8px 0; border-top:.5px solid #3a2f5c; }}
  .cname {{ flex:0 0 128px; font-weight:600; font-size:14px; }}
  .cvals {{ font-size:14px; line-height:1.5; color:#ddd5f5; }}
  .cvals b {{ color:#f6f2ff; }}
  .cvals a {{ color:#f6f2ff; text-decoration:underline dotted; text-underline-offset:2px; }}
  .foot {{ color:#a89ec7; font-size:13px; line-height:1.55; margin-top:28px; }}
</style>
</head>
<body>
<div class="wrap">
  <a class="brand" href="../">where to <span>where</span></a>
  <div class="hero">
    {poster}
    <div>
      <h1>Where to watch {title}</h1>
      <p class="k">{kind_label} &middot; {year}{rating}</p>
      <p class="ov">{overview}</p>
      <a class="cta" href="../?t={tid}">Open in Where to Where</a>
      <p class="stats">{stats}</p>
      <p class="sum">{summary}</p>
    </div>
  </div>
  <h2>Every country, every way</h2>
  {rows}
  <p class="foot">Availability checked {checked}. Watch-provider data by JustWatch (via TMDB). This product uses the TMDB API but is not endorsed or certified by TMDB. Streaming line-ups change often — the live app re-checks on demand.</p>
  <p class="foot"><a href="../">Search any other title in Where to Where</a></p>
</div>
</body>
</html>
"""


def build():
    light = load_js_var(PAGES / "catalog-data.js", "WTW_CATALOG")
    heavy_root = load_js_var(PAGES / "catalog-heavy.js", "WTW_CATALOG_HEAVY")
    if "t" in heavy_root:
        # Dictionary-encoded heavy file (Dec 14, 2026): service names
        # ship once in "d"; avail cells under "t" hold indexes. Decode
        # back to names — the same decode the app performs on merge.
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
    names = country_names()
    cat = json.loads((HERE / "data" / "catalog.json").read_text(encoding="utf-8"))
    checked = str(cat.get("fetched_at", ""))[:10] or date.today().isoformat()

    OUT.mkdir(exist_ok=True)
    made = {}
    for t in light:
        if not t.get("offers"):
            continue
        heavy_e = heavy.get(t["id"]) or {}
        avail = heavy_e.get("avail") or {}
        if not avail:
            continue
        title = t["title"]
        year = t.get("year") or ""
        codes = sorted(avail, key=lambda c: names.get(c, c))
        stream_c = sum(1 for c in codes if (avail[c].get("s") or []))
        free_c = sum(1 for c in codes if (avail[c].get("f") or []))
        rows = []
        for c in codes:
            cell = avail[c]
            lines = []
            if cell.get("s"):
                lines.append("<b>Stream:</b> " + ", ".join(svc_html(n, title) for n in cell["s"]))
            rb = []
            if cell.get("r"):
                rb.append("Rent: " + ", ".join(svc_html(n, title) for n in cell["r"]))
            if cell.get("b"):
                rb.append("Buy: " + ", ".join(svc_html(n, title) for n in cell["b"]))
            if rb:
                lines.append(" &middot; ".join(rb))
            if cell.get("f"):
                lines.append("<b>Free:</b> " + ", ".join(svc_html(n, title) for n in cell["f"]))
            if not lines:
                continue
            rows.append('<div class="row"><span class="cname">%s</span><span class="cvals">%s</span></div>'
                        % (html.escape(names.get(c, c)), "<br />".join(lines)))
        def svc_list(names, cap=3):
            names = list(names)
            if len(names) > cap:
                return ", ".join(names[:cap]) + " and more"
            if len(names) > 1:
                return ", ".join(names[:-1]) + " and " + names[-1]
            return names[0] if names else ""
        rent_c = sum(1 for c in codes if (avail[c].get("r") or []))
        buy_c = sum(1 for c in codes if (avail[c].get("b") or []))
        clauses = []
        if stream_c:
            clauses.append("streaming in %d" % stream_c)
        if free_c:
            clauses.append("free in %d" % free_c)
        if rent_c:
            clauses.append("to rent in %d" % rent_c)
        if buy_c:
            clauses.append("to buy in %d" % buy_c)
        summary = "%s (%s) is available in %d countries: %s." % (
            title, year, len(codes),
            (", ".join(clauses[:-1]) + " and " + clauses[-1]) if len(clauses) > 1 else (clauses[0] if clauses else "listed"))
        def fam_list(names):
            out = []
            for n in names:
                f = svc_family(n)
                if f not in out:
                    out.append(f)
            return out
        # Widest-reaching streaming services, by number of countries.
        fam_countries = {}
        for c in codes:
            for f in fam_list(avail[c].get("s") or []):
                fam_countries.setdefault(f, set()).add(c)
        top_fams = sorted(fam_countries.items(), key=lambda kv: (-len(kv[1]), kv[0]))[:3]
        top_fams = [kv for kv in top_fams if len(kv[1]) >= 2]
        if top_fams:
            summary += " The widest reach is on " + ", ".join(
                "%s (streaming in %d countries)" % (f, len(cs)) for f, cs in top_fams) + "."
        # Free highlights: country + service pairs.
        free_pairs = []
        for c in codes:
            fams = fam_list(avail[c].get("f") or [])
            if fams:
                free_pairs.append("%s on %s" % (names.get(c, c), fams[0]))
        if free_pairs:
            shown = free_pairs[:3]
            summary += " You can watch it free in %s%s." % (
                ", ".join(shown),
                (" and %d more countries" % (len(free_pairs) - 3)) if len(free_pairs) > 3 else "")
        # Pay-per-view-only countries: rent/buy but no stream or free.
        ppv = [names.get(c, c) for c in codes
               if (avail[c].get("r") or avail[c].get("b")) and not (avail[c].get("s") or avail[c].get("f"))]
        if ppv:
            if len(ppv) <= 3:
                ppv_txt = ppv[0] if len(ppv) == 1 else (" and ".join(ppv) if len(ppv) == 2 else ", ".join(ppv[:-1]) + " and " + ppv[-1])
                summary += " In %s, it is pay-per-view only — rent or buy, with no streaming or free option." % ppv_txt
            else:
                summary += " In %d countries it is pay-per-view only — rent or buy, with no streaming or free option." % len(ppv)
        us = avail.get("US")
        if us:
            bits = []
            if us.get("s"):
                bits.append("streams on " + svc_list(fam_list(us["s"])))
            if us.get("f"):
                bits.append("is free on " + svc_list(fam_list(us["f"])))
            if us.get("r"):
                bits.append("rents on " + svc_list(fam_list(us["r"])))
            if us.get("b"):
                bits.append("can be bought on " + svc_list(fam_list(us["b"])))
            if bits:
                summary += " In the United States, it " + "; ".join(bits) + "."
        summary = html.escape(summary)
        stats = "%d countries listed &middot; streams in %d" % (len(codes), stream_c)
        if free_c:
            stats += " &middot; free in %d" % free_c
        top_services = []
        for c in codes:
            for n in (avail[c].get("s") or []):
                fam = svc_family(n)
                if fam not in top_services:
                    top_services.append(fam)
        meta_desc = ("Where to watch %s (%s) in every country: streaming on %s and more. "
                     "Full stream, free, rent and buy listings by country, checked daily."
                     % (title, year, ", ".join(top_services[:3]) or "major services"))
        poster = t.get("poster")
        jsonld = json.dumps({
            "@context": "https://schema.org",
            "@type": "Movie" if t["kind"] == "movie" else "TVSeries",
            "name": title,
            "datePublished": str(year),
            "image": poster,
            "description": (heavy_e.get("overview") or "")[:300],
        }, ensure_ascii=False)
        page = PAGE.format(
            title_tag=html.escape("Where to watch %s (%s) — by country | Where to Where" % (title, year), quote=True),
            meta_desc=html.escape(meta_desc, quote=True),
            canonical="%s/titles/%s" % (BASE, t["id"]),
            og_image=('<meta property="og:image" content="%s" />\n' % html.escape(poster, quote=True)) if poster else "",
            jsonld=jsonld,
            poster=('<img src="%s" alt="%s poster" />' % (html.escape(poster, quote=True), html.escape(title, quote=True))) if poster else "",
            title=html.escape(title),
            kind_label="Movie" if t["kind"] == "movie" else "TV show",
            year=html.escape(str(year)),
            rating=(" &middot; &#9733; %.1f on TMDB" % float(t["rating"])) if t.get("rating") else "",
            overview=html.escape(heavy_e.get("overview") or ""),
            tid=html.escape(t["id"], quote=True),
            stats=stats,
            summary=summary,
            rows="\n  ".join(rows),
            checked=html.escape(checked),
        )
        fname = "%s.html" % t["id"]
        (OUT / fname).write_text(page, encoding="utf-8")
        made[t["id"]] = hashlib.sha256(page.encode("utf-8")).hexdigest()

    today = date.today().isoformat()
    urls = ["%s/" % BASE] + ["%s/titles/%s" % (BASE, tid) for tid in sorted(made)]
    sitemap = ['<?xml version="1.0" encoding="UTF-8"?>',
               '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for u in urls:
        sitemap.append("  <url><loc>%s</loc><lastmod>%s</lastmod><changefreq>daily</changefreq></url>" % (u, today))
    sitemap.append("</urlset>")
    (OUT / "sitemap.xml").write_text("\n".join(sitemap) + "\n", encoding="utf-8")
    (OUT / "manifest.json").write_text(json.dumps(made, indent=1, sort_keys=True), encoding="utf-8")
    print("generated %d title pages + sitemap (%d urls)" % (len(made), len(urls)))
    return made


if __name__ == "__main__":
    build()
