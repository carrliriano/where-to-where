#!/home/hatch/workspace/tools/cfpages-venv/bin/python
"""Regenerate the per-title SEO pages and publish the whole site to
Cloudflare Pages (the site has been hosted there since Dec 14, 2026;
the GitHub Pages repo it used before was deleted the same day).

Flow: gen_title_pages.build() -> diff title pages + sitemap against the
last deployed hashes (kept in title-pages/deployed.json) to build the
IndexNow change list -> deploy_pages.build_tree() + deploy() (whole-tree
Direct Upload; Cloudflare dedupes unchanged blobs server-side) -> save
state and ping IndexNow with the changed public URLs. Public title URLs
are extensionless (Pages 308-redirects the .html form to the clean URL).
Exits non-zero if the deployment fails.
"""
import hashlib
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "title-pages"
STATE = OUT / "deployed.json"
SITE = "https://wheretowhere.org/"
# IndexNow (Bing/Yandex/DuckDuckGo discovery): the key is public by
# design — it is hosted at KEY_LOCATION and proves the submissions
# come from the site's owner. Best-effort: a failed ping never fails
# the publish.
INDEXNOW_KEY = "5a8d24280633ca4ff70c0e6ba9bc3699"
INDEXNOW_ENABLED = True
KEY_LOCATION = "https://wheretowhere.org/%s.txt" % INDEXNOW_KEY


def indexnow_submit(urls):
    if not urls:
        return
    payload = json.dumps({
        "host": "wheretowhere.org",
        "key": INDEXNOW_KEY,
        "keyLocation": KEY_LOCATION,
        "urlList": urls[:10000],
    }).encode("utf-8")
    # api.indexnow.org itself never answers from this network (reads
    # hang past 60s), but IndexNow is a shared protocol: a submission
    # accepted by any participating engine is shared with the rest.
    # Bing answers fast and is the engine that matters here.
    for endpoint in ("https://www.bing.com/indexnow",
                     "https://yandex.com/indexnow",
                     "https://api.indexnow.org/indexnow"):
        req = urllib.request.Request(
            endpoint, data=payload, method="POST",
            headers={"Content-Type": "application/json; charset=utf-8"})
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                print("indexnow: submitted %d urls via %s -> HTTP %d"
                      % (len(urls), endpoint.split("/")[2], resp.status))
                return
        except urllib.error.HTTPError as e:
            print("indexnow: %s -> HTTP %d (continuing)" % (endpoint.split("/")[2], e.code))
            return
        except Exception as e:
            print("indexnow: %s failed (%s) — trying next" % (endpoint.split("/")[2], e))
    print("indexnow: all endpoints failed — continuing")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    sys.path.insert(0, str(HERE))
    import gen_title_pages
    import deploy_pages
    made = gen_title_pages.build()
    # Drop stale pages (titles/countries that left the catalog):
    # build_tree ships everything in OUT, so orphans would otherwise
    # deploy forever. made keys are public paths.
    def public_path_for(f, sub):
        if sub == "":
            return "titles/" + f.stem
        if sub == "es":
            return "es/titles/" + f.stem
        if sub == "countries":
            return "countries" if f.stem == "index" else "countries/" + f.stem
        if sub == "genres":
            return "genres" if f.stem == "index" else "genres/" + f.stem
        return None
    for sub in ("", "es", "countries", "genres"):
        d = OUT if sub == "" else OUT / sub
        if not d.exists():
            continue
        for stale in d.glob("*.html"):
            pp = public_path_for(stale, sub)
            if pp is not None and pp not in made:
                stale.unlink()

    prev = {}
    if STATE.exists():
        prev = json.loads(STATE.read_text(encoding="utf-8"))

    current = dict(made)
    changed_urls = []
    current["sitemap.xml"] = digest(OUT / "sitemap.xml")
    for public_path, h in sorted(current.items()):
        if prev.get(public_path) != h:
            changed_urls.append(SITE + public_path)
    for public_path in sorted(set(prev) - set(current)):
        changed_urls.append(SITE + public_path)
    if SITE + "sitemap.xml" in changed_urls:
        changed_urls.append(SITE)

    deploy_pages.build_tree()
    if not deploy_pages.deploy():
        print("title pages: DEPLOYMENT FAILED")
        return 1
    STATE.write_text(json.dumps(current, indent=1), encoding="utf-8")
    print("title pages: %d tracked, %d changed urls" % (len(current), len(changed_urls)))
    if changed_urls and INDEXNOW_ENABLED:
        indexnow_submit(changed_urls)
    return 0


if __name__ == "__main__":
    sys.exit(main())
