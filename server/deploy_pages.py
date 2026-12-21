#!/home/hatch/workspace/tools/cfpages-venv/bin/python
"""Deploy the Where to Where site to Cloudflare Pages (project: where-to-where)
via the Direct Upload API, following wrangler's protocol exactly:
hash = BLAKE3(base64(content) + extension) hex[:32]; asset upload is a JSON
array of {key, value(base64), metadata:{contentType}, base64:true}.
Account calls use the custom.cloudflare secure connection; asset calls use
the short-lived JWT from upload-token. Run with the cfpages venv python.

build_tree() assembles the deployable tree into site-tree/ from the live
sources (pages-app/, title-pages/, root-files/, stubs/). deploy() uploads
whatever changed and creates a production deployment.
"""
import base64, json, mimetypes, shutil, sys, urllib.request, urllib.error
from pathlib import Path
from blake3 import blake3
sys.path.insert(0, "/opt/muse/skills/custom-connector-setup/bin")
sys.path.insert(0, str(Path.home() / "workspace/custom-connectors/custom.cloudflare/bin"))
from cf import call as cf_call
from dynamic_credentials import add_surrogate_to_request, read_json_response

HERE = Path(__file__).resolve().parent
ACCT = "cf73046f979f71f6f6c41413ac61cc14"
PROJECT = "where-to-where"
API = "https://api.cloudflare.com/client/v4"
TREE = HERE / "site-tree"
APP_FILES = ["index.html", "catalog-data.js", "catalog-heavy.js", "catalog-providers.js",
             "manifest.webmanifest", "icon-192.png", "icon-512.png", "apple-touch-icon.png",
             "favicon-16.png", "favicon-32.png", "favicon.ico",
             "apple-touch-icon-180x180.png", "apple-touch-icon-167x167.png",
             "apple-touch-icon-152x152.png", "apple-touch-icon-120x120.png",
             "wtw-icon-16.png", "wtw-icon-32.png", "wtw-favicon.ico", "wtw-touch-180.png",
             "wtw-touch-167.png", "wtw-touch-152.png", "wtw-touch-120.png"]
EXTRA_TYPES = {".webmanifest": "application/manifest+json", ".js": "application/javascript",
               ".xml": "application/xml", ".md": "text/markdown"}

def build_tree():
    if TREE.exists():
        shutil.rmtree(TREE)
    (TREE / "titles").mkdir(parents=True)
    for name in APP_FILES:
        shutil.copy2(HERE / "pages-app" / name, TREE / name)
    for name in ("robots.txt", "llms.txt", "privacy.html", "ads.txt", "about.html"):
        shutil.copy2(HERE / "root-files" / name, TREE / name)
    key = (HERE / "title-pages" / "indexnow-key.txt").read_text(encoding="utf-8").strip()
    shutil.copy2(HERE / "title-pages" / "indexnow-key.txt", TREE / ("%s.txt" % key))
    shutil.copy2(HERE / "title-pages" / "sitemap.xml", TREE / "sitemap.xml")
    for f in (HERE / "title-pages").glob("*.html"):
        shutil.copy2(f, TREE / "titles" / f.name)
    es_dir = HERE / "title-pages" / "es"
    if es_dir.exists():
        (TREE / "es" / "titles").mkdir(parents=True, exist_ok=True)
        for f in es_dir.glob("*.html"):
            shutil.copy2(f, TREE / "es" / "titles" / f.name)
    c_dir = HERE / "title-pages" / "countries"
    if c_dir.exists():
        (TREE / "countries").mkdir(parents=True, exist_ok=True)
        for f in c_dir.glob("*.html"):
            shutil.copy2(f, TREE / "countries" / f.name)
    gn_dir = HERE / "title-pages" / "genres"
    if gn_dir.exists():
        (TREE / "genres").mkdir(parents=True, exist_ok=True)
        for f in gn_dir.glob("*.html"):
            shutil.copy2(f, TREE / "genres" / f.name)
    g_dir = HERE / "root-files" / "guides"
    if g_dir.exists():
        (TREE / "guides").mkdir(parents=True, exist_ok=True)
        for f in g_dir.glob("*.html"):
            shutil.copy2(f, TREE / "guides" / f.name)
    shutil.copytree(HERE / "stubs" / "where-to-where", TREE / "where-to-where")
    return TREE

def file_hash(data: bytes, ext: str) -> str:
    h = blake3(base64.b64encode(data))
    h.update(ext.encode())
    return h.hexdigest()[:32]

def content_type(name: str) -> str:
    ext = Path(name).suffix.lower()
    if ext in EXTRA_TYPES:
        return EXTRA_TYPES[ext]
    return mimetypes.guess_type(name)[0] or "application/octet-stream"

def jwt_call(method, path, jwt, payload=None):
    req = urllib.request.Request(API + path, data=json.dumps(payload).encode() if payload is not None else None,
                                 method=method,
                                 headers={"Authorization": "Bearer " + jwt, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=180) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        try:
            return json.loads(e.read().decode())
        except Exception:
            return {"success": False, "errors": [{"message": "HTTP %d" % e.code}]}

def deploy():
    files = {}
    for f in sorted(TREE.rglob("*")):
        if f.is_file():
            rel = "/" + f.relative_to(TREE).as_posix()
            data = f.read_bytes()
            files[rel] = (file_hash(data, f.suffix.lstrip(".")), data)
    manifest = {p: h for p, (h, _) in files.items()}
    hashes = sorted(set(manifest.values()))
    print("tree: %d files, %d unique blobs" % (len(files), len(hashes)))

    r = cf_call("GET", f"/accounts/{ACCT}/pages/projects/{PROJECT}/upload-token")
    if not r.get("success"):
        print("upload-token FAILED:", r.get("errors")); return False
    jwt = r["result"]["jwt"]

    r = jwt_call("POST", "/pages/assets/check-missing", jwt, {"hashes": hashes})
    if not r.get("success"):
        print("check-missing FAILED:", r.get("errors")); return False
    missing = sorted(set(r["result"]))
    print("missing blobs:", len(missing))

    by_hash = {}
    for p, (h, data) in files.items():
        by_hash.setdefault(h, (p, data))
    BATCH = 50
    for i in range(0, len(missing), BATCH):
        chunk = missing[i:i + BATCH]
        payload = [{"key": h, "value": base64.b64encode(by_hash[h][1]).decode(),
                    "metadata": {"contentType": content_type(by_hash[h][0])}, "base64": True} for h in chunk]
        r = jwt_call("POST", "/pages/assets/upload", jwt, payload)
        if not r.get("success"):
            print("upload FAILED:", json.dumps(r.get("errors"))[:400]); return False
        print("uploaded batch:", len(chunk))

    r = jwt_call("POST", "/pages/assets/upsert-hashes", jwt, {"hashes": hashes})
    if not r.get("success"):
        print("upsert-hashes note (non-fatal):", r.get("errors"))

    boundary = "----wtwdeploy"
    body = ("--" + boundary + "\r\n"
            'Content-Disposition: form-data; name="manifest"\r\n\r\n'
            + json.dumps(manifest) + "\r\n"
            "--" + boundary + "--\r\n").encode()
    req = urllib.request.Request(API + f"/accounts/{ACCT}/pages/projects/{PROJECT}/deployments",
                                 data=body, method="POST",
                                 headers={"Content-Type": "multipart/form-data; boundary=" + boundary})
    add_surrogate_to_request(req, "custom.cloudflare", allowed_hosts=["api.cloudflare.com"])
    try:
        with urllib.request.urlopen(req, timeout=180) as resp:
            r = read_json_response(resp)
    except urllib.error.HTTPError as e:
        r = json.loads(e.read().decode())
    if not r.get("success"):
        print("deployment FAILED:", json.dumps(r.get("errors"))[:500]); return False
    res = r["result"]
    print("deployment:", res.get("id"), "| url:", res.get("url"), "| env:", res.get("environment"))
    return True

def main():
    build_tree()
    sys.exit(0 if deploy() else 1)

if __name__ == "__main__":
    main()
