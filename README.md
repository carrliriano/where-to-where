# Where to Where

**Search any movie or TV show and see where it streams, rents, buys, or plays free — in every country.**

🔎 **Live demo: https://wheretowhere.org/**

Streaming catalogs are different in every country. A film that's on Netflix in
Canada might be on Max in Spain, free with ads in the US, and unavailable in
Uruguay. Where to Where answers the only question that matters — *where can I
watch this, where I am (or where my VPN is)?* — with one search bar and a
per-country table of every way to watch.

## Features

- **One search bar.** Instant matches from a small built-in catalog, plus live
  TMDB search for everything else — any title, pulled in realtime.
- **Every country, every way.** For each title: a country-by-country table of
  Stream / Free / Rent / Buy offers, filterable by service and by country.
- **Cross-checked data.** TMDB availability is merged with Movie of the
  Night's Streaming Availability API; entries found by only one source are
  tagged, and rent/buy prices and deep links come along when available.
- **Fast by design.** The homepage catalog is deliberately tiny (trending +
  popular titles, refreshed daily); everything else is fetched live. Data
  files load and merge in small slices so the page never freezes on a phone.
- **Ten languages.** English, Español, Português, Français, Deutsch, Italiano,
  日本語, 한국어, 中文, Tiếng Việt — the interface follows your device language.
- **No account, no tracking wall.** Privacy-friendly visit stats via
  GoatCounter; nothing about what you search is sold or shared.

## Downloads

- **Android:** grab the ready-to-install APK from
  [Releases](https://github.com/carrliriano/where-to-where/releases) and allow
  "install from unknown sources" when Android asks. It's a WebView shell
  around the live site, so it stays current on its own.
- **iOS:** Apple does not allow distributing installable `.ipa` files outside
  the App Store / TestFlight, and free-signed builds only run on the
  builder's own devices for 7 days — so there is no public `.ipa` download.
  Build the tiny WebView shell in [`ios/`](ios/) with Xcode (free Personal
  Team signing works) and it runs on your iPhone. Or just add the live site
  to your Home Screen — same thing, zero install.

## Repository layout

| Folder | What it is |
| --- | --- |
| [`web/`](web/) | The whole web app: one self-contained `index.html` plus the generated catalog data files and icons. Serve the folder statically and it works. |
| [`server/`](server/) | The realtime backend (`server.py`, stdlib-only Python) plus the daily catalog pipeline (`refresh.py`, `republish_pages.py`, `tmdb_client.py`). |
| [`android/`](android/) | Android WebView wrapper source (single `MainActivity`). |
| [`ios/`](ios/) | iOS WebView wrapper — a small SwiftUI + WKWebView Xcode project. |

## Running it yourself

**Web app only:** serve `web/` with any static host, e.g.
`python3 -m http.server -d web`. Out of the box it shows the bundled catalog
and talks to the public demo server for live lookups; point `BASE` and
`XCHECK_BASE` in `web/index.html` at your own backend to self-host
everything.

**Backend (live search + providers + cross-check):**

```sh
cd server
TMDB_API_KEY=your_key python3 server.py   # listens on 127.0.0.1:8791
```

- `TMDB_API_KEY` — free from
  [themoviedb.org/settings/api](https://www.themoviedb.org/settings/api).
  Required for `/search` and `/providers`.
- `MOTN_API_KEY` (optional) — a
  [Movie of the Night / Streaming Availability](https://developers.movieofthenight.com/)
  key enables the cross-check endpoint (`/crosscheck`). The live demo's
  backend runs as a Cloudflare Worker at api.wheretowhere.org;
  `server.py` and `render.yaml` remain as a self-hosting example.

**Refreshing the catalog:** `refresh.py` pulls the homepage minimum from TMDB
into `data/catalog.json`; `republish_pages.py` rebuilds the web data files
from it (it verifies counts, posters and ids before writing anything). Both
use the path constants at the top of the file — adjust to your layout.

## Data & attribution

Availability data comes from TMDB (via JustWatch's dataset) and, for the
cross-check, the Streaming Availability API.

> This product uses the TMDB API but is not endorsed or certified by TMDB.

## License

[MIT](LICENSE) © Carlos Rodriguez-Liriano. Build on it, fork it, ship your
own — just keep the TMDB attribution above wherever TMDB data is shown.
