#!/usr/bin/env python3
"""Build this site and publish it to Cloudflare Pages (direct upload).

Usage
-----
    python3 deploy.py                # build and deploy
    python3 deploy.py --build-only   # build only, no upload

Authentication
--------------
The Cloudflare API token is read from `$CLOUDFLARE_API_TOKEN` and is never
stored in this repository. The account defaults to this site's Cloudflare
account; set `$CLOUDFLARE_ACCOUNT_ID` to use another one. `$PAGES_PROJECT`
overrides the Pages project name, which defaults to this folder's name.

Upload protocol (the documented Pages direct-upload flow)
---------------------------------------------------------
    1. GET  /accounts/{id}/pages/projects/{project}/upload-token  -> short-lived JWT
    2. POST /pages/assets/check-missing                           -> hashes the server lacks
    3. POST /pages/assets/upload                                  -> the missing files, base64
    4. POST /pages/assets/upsert-hashes                           -> keep the hash set alive
    5. POST /accounts/{id}/pages/projects/{project}/deployments   -> manifest
    6. GET  .../deployments/{id} until latest_stage is deploy/success

Adding an article means adding a Markdown file under content/posts/ and running
this script.
"""

import base64
import hashlib
import json
import mimetypes
import os
import subprocess
import sys
import time
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent
BUILDER = ROOT / "_shared" / "build.py"
DIST = ROOT / "dist"

ACCOUNT_ID = os.environ.get("CLOUDFLARE_ACCOUNT_ID", "4332b7b99fccebff9b295013c1c36e42")
API = "https://api.cloudflare.com/client/v4"

SITE = json.loads((ROOT / "site.json").read_text(encoding="utf-8"))
DOMAIN = SITE["domain"].rstrip("/")
PROJECT = os.environ.get("PAGES_PROJECT") or ROOT.name
DOMAINS = [DOMAIN, f"www.{DOMAIN}"]


def token() -> str:
    value = os.environ.get("CLOUDFLARE_API_TOKEN", "")
    if not value:
        sys.exit(
            "CLOUDFLARE_API_TOKEN is empty in this shell. Pass it by name on the command line:\n"
            '  CLOUDFLARE_API_TOKEN="$CLOUDFLARE_API_TOKEN" python3 deploy.py'
        )
    return value


def auth() -> dict:
    return {"Authorization": f"Bearer {token()}"}


def call(method: str, path: str, **kwargs) -> dict:
    response = requests.request(method, API + path, headers=auth(), timeout=180, **kwargs)
    try:
        payload = response.json()
    except ValueError:
        payload = {"success": False, "errors": [{"message": response.text[:400]}]}
    if not payload.get("success"):
        raise RuntimeError(f"{method} {path} failed ({response.status_code}): {payload.get('errors')}")
    return payload


def build() -> Path:
    subprocess.run([sys.executable, str(BUILDER), str(ROOT)], check=True)
    if not (DIST / "index.html").exists():
        raise RuntimeError("build produced no index.html")
    return DIST


def ensure_project() -> None:
    response = requests.get(
        f"{API}/accounts/{ACCOUNT_ID}/pages/projects/{PROJECT}", headers=auth(), timeout=60
    )
    if response.status_code == 200 and response.json().get("success"):
        return
    call("POST", f"/accounts/{ACCOUNT_ID}/pages/projects", json={"name": PROJECT, "production_branch": "main"})
    print(f"  created Pages project {PROJECT}")


def collect(dist: Path):
    manifest, files = {}, {}
    for path in sorted(dist.rglob("*")):
        if not path.is_file():
            continue
        relative = "/" + path.relative_to(dist).as_posix()
        content = path.read_bytes()
        key = hashlib.sha256(content).hexdigest()[:32]
        manifest[relative] = key
        files[key] = (content, mimetypes.guess_type(path.name)[0] or "application/octet-stream")
    return manifest, files


def upload_assets(files: dict) -> None:
    jwt = requests.get(
        f"{API}/accounts/{ACCOUNT_ID}/pages/projects/{PROJECT}/upload-token", headers=auth(), timeout=60
    ).json()["result"]["jwt"]
    jwt_auth = {"Authorization": f"Bearer {jwt}"}

    def post(path, payload):
        response = requests.post(
            API + path,
            headers={**jwt_auth, "Content-Type": "application/json"},
            data=json.dumps(payload),
            timeout=180,
        )
        data = response.json()
        if not data.get("success"):
            raise RuntimeError(f"POST {path} -> {response.status_code} {data.get('errors')}")
        return data.get("result")

    missing = post("/pages/assets/check-missing", {"hashes": list(files)})
    batch = []
    for key in missing:
        content_, mime = files[key]
        batch.append(
            {
                "key": key,
                "value": base64.b64encode(content_).decode(),
                "metadata": {"contentType": mime},
                "base64": True,
            }
        )
    for start in range(0, len(batch), 50):
        post("/pages/assets/upload", batch[start : start + 50])
    post("/pages/assets/upsert-hashes", {"hashes": list(files)})
    print(f"  {len(files)} files, {len(batch)} uploaded, {len(files) - len(batch)} already on the server")


def deploy(dist: Path) -> str:
    manifest, files = collect(dist)
    upload_assets(files)
    payload = call(
        "POST",
        f"/accounts/{ACCOUNT_ID}/pages/projects/{PROJECT}/deployments",
        files={"manifest": (None, json.dumps(manifest), "application/json")},
        data={"branch": "main"},
    )
    deployment_id = payload["result"]["id"]
    for _ in range(40):
        state = call("GET", f"/accounts/{ACCOUNT_ID}/pages/projects/{PROJECT}/deployments/{deployment_id}")["result"]
        stage = state.get("latest_stage") or {}
        if stage.get("name") == "deploy" and stage.get("status") == "success":
            print(f"  deployed {len(manifest)} files -> {state.get('url')}")
            return state.get("url", "")
        if stage.get("status") == "failure":
            raise RuntimeError(f"deployment failed ({stage})")
        time.sleep(5)
    raise RuntimeError(f"deployment {deployment_id} did not finish in time")


def attach_domains() -> str:
    status = []
    existing = {
        d["name"]: d.get("status")
        for d in call("GET", f"/accounts/{ACCOUNT_ID}/pages/projects/{PROJECT}/domains")["result"]
    }
    for domain in DOMAINS:
        if domain in existing:
            status.append(f"{domain}={existing[domain]}")
            continue
        try:
            result = call("POST", f"/accounts/{ACCOUNT_ID}/pages/projects/{PROJECT}/domains", json={"name": domain})
            status.append(f"{domain}={result['result'].get('status')}")
            print(f"  attached domain: {domain}")
        except RuntimeError as exc:
            print(f"  could not attach {domain}: {exc}")
    return "  domains: " + ", ".join(status)


def main() -> None:
    build_only = "--build-only" in sys.argv
    dist = build()
    if build_only:
        return
    ensure_project()
    deploy(dist)
    print(attach_domains())


if __name__ == "__main__":
    main()
