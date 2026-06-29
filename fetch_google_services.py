#!/usr/bin/env python3
"""Download google-services.json for the NEO Android app (com.message.neo).

Uses server/firebase-service-account.json (server admin key — never ship in the app).
Writes server/google-services.json and copies to ../android/app/google-services.json.

Run: cd server && ./venv/bin/python fetch_google_services.py
"""
from __future__ import annotations

import base64
import json
import shutil
import sys
import time
from pathlib import Path

import google.auth.transport.requests
from google.oauth2 import service_account

ROOT = Path(__file__).resolve().parent
SERVICE_ACCOUNT = ROOT / "firebase-service-account.json"
OUT_SERVER = ROOT / "google-services.json"
OUT_ANDROID = ROOT.parent / "android" / "app" / "google-services.json"
PACKAGE_NAME = "com.message.neo"
PROJECT_ID = "neoone-d3486"
SCOPES = ["https://www.googleapis.com/auth/cloud-platform"]
BASE = "https://firebase.googleapis.com/v1beta1"


def _session() -> google.auth.transport.requests.AuthorizedSession:
    creds = service_account.Credentials.from_service_account_file(
        str(SERVICE_ACCOUNT),
        scopes=SCOPES,
    )
    return google.auth.transport.requests.AuthorizedSession(creds)


def _list_android_apps(session: google.auth.transport.requests.AuthorizedSession) -> list[dict]:
    url = f"{BASE}/projects/{PROJECT_ID}/androidApps"
    apps: list[dict] = []
    page_token = None
    while True:
        params = {"pageToken": page_token} if page_token else None
        resp = session.get(url, params=params, timeout=60)
        resp.raise_for_status()
        data = resp.json()
        apps.extend(data.get("apps", []))
        page_token = data.get("nextPageToken")
        if not page_token:
            break
    return apps


def _create_android_app(session: google.auth.transport.requests.AuthorizedSession) -> dict:
    url = f"{BASE}/projects/{PROJECT_ID}/androidApps"
    body = {"packageName": PACKAGE_NAME, "displayName": "Neo One"}
    resp = session.post(url, json=body, timeout=60)
    resp.raise_for_status()
    op = resp.json()
    op_name = op.get("name")
    if not op_name:
        raise RuntimeError(f"Unexpected create response: {op}")

    for _ in range(30):
        poll = session.get(f"{BASE}/{op_name}", timeout=60)
        poll.raise_for_status()
        result = poll.json()
        if result.get("done"):
            return result.get("response", {})
        time.sleep(2)
    raise TimeoutError("Timed out creating Android app in Firebase")


def _download_config(
    session: google.auth.transport.requests.AuthorizedSession, app_name: str
) -> bytes:
    app_id = app_name.split("/")[-1]
    url = f"{BASE}/projects/-/androidApps/{app_id}/config"
    resp = session.get(url, timeout=60)
    resp.raise_for_status()
    payload = resp.json()
    contents = payload.get("configFileContents")
    if not contents:
        raise RuntimeError("Firebase returned empty configFileContents")
    return base64.b64decode(contents)


def main() -> int:
    if not SERVICE_ACCOUNT.exists():
        print(f"ERROR: Missing {SERVICE_ACCOUNT}", file=sys.stderr)
        return 1

    session = _session()
    apps = _list_android_apps(session)
    match = next((a for a in apps if a.get("packageName") == PACKAGE_NAME), None)
    if match is None:
        print(f"No Android app for {PACKAGE_NAME}; creating…")
        match = _create_android_app(session)

    app_name = match.get("name")
    if not app_name:
        raise RuntimeError(f"Android app missing name: {match}")

    raw = _download_config(session, app_name)
    json.loads(raw.decode("utf-8"))

    OUT_SERVER.write_bytes(raw)
    OUT_ANDROID.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(OUT_SERVER, OUT_ANDROID)
    print(f"Wrote {OUT_SERVER}")
    print(f"Copied to {OUT_ANDROID}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
