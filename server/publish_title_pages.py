#!/usr/bin/env python3
"""Regenerate the per-title SEO pages and sync them to GitHub Pages.

Change detection uses git blob SHAs: a file is uploaded only when its
content differs from what the repo already holds, and pages for titles
that left the catalog are deleted. State (the ids published last time)
lives in title-pages/published.json. Exits non-zero if any upload or
delete fails.
"""
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "title-pages"
GH = Path.home() / "workspace/custom-connectors/custom.github/bin/gh.py"
REPO = "carrliriano/carrliriano.github.io"
STATE = OUT / "published.json"


def gh(*args):
    r = subprocess.run(["python3", str(GH), *args], capture_output=True, text=True)
    return r


def blob_sha(path):
    r = subprocess.run(["git", "hash-object", str(path)], capture_output=True, text=True)
    return r.stdout.strip()


def remote_sha(path):
    r = gh("get", REPO, path)
    if r.returncode != 0:
        return None
    try:
        return json.loads(r.stdout[r.stdout.index("{"):])["sha"]
    except Exception:
        return None


def main():
    sys.path.insert(0, str(HERE))
    import gen_title_pages
    made = gen_title_pages.build()

    prev = {}
    if STATE.exists():
        prev = json.loads(STATE.read_text(encoding="utf-8"))

    failures = []
    uploaded = skipped = 0
    targets = [(OUT / ("%s.html" % tid), "where-to-where/titles/%s.html" % tid) for tid in sorted(made)]
    targets.append((OUT / "sitemap.xml", "where-to-where/sitemap.xml"))
    for local, remote in targets:
        if blob_sha(local) == remote_sha(remote):
            skipped += 1
            continue
        r = gh("put", REPO, remote, str(local), "Where to Where — title pages sync")
        if r.returncode == 0 and '"commit_sha"' in r.stdout:
            uploaded += 1
        else:
            failures.append(remote)
            print("FAILED upload:", remote, r.stdout[:200], r.stderr[:200])

    deleted = 0
    for tid in sorted(set(prev) - set(made)):
        remote = "where-to-where/titles/%s.html" % tid
        r = gh("del", REPO, remote, "Where to Where — title pages sync (title left catalog)")
        if r.returncode == 0:
            deleted += 1
        else:
            failures.append(remote + " (delete)")
            print("FAILED delete:", remote, r.stdout[:200], r.stderr[:200])

    if not failures:
        STATE.write_text(json.dumps(sorted(made), indent=1), encoding="utf-8")
    print("title pages: %d uploaded, %d unchanged, %d deleted, %d failed"
          % (uploaded, skipped, deleted, len(failures)))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
