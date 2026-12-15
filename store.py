#!/usr/bin/env python3
"""Tiny GitHub-backed JSON store (Render free tier has no disk).

Env:
  DATA_REPO    owner/repo          e.g. raufzen/craft-bot-data
  GITHUB_TOKEN personal token with repo scope
  DATA_BRANCH  branch (default: main)

Files used: pool.json, state.json  (state.json holds {"state":..., "users":...})
"""

import base64
import json
import os
import threading
import time
import urllib.error
import urllib.request

REPO = (os.environ.get("DATA_REPO") or "").strip()
TOKEN = (os.environ.get("GITHUB_TOKEN") or os.environ.get("DATA_TOKEN") or "").strip()
BRANCH = (os.environ.get("DATA_BRANCH") or "main").strip()
API = "https://api.github.com"

_LOCK = threading.Lock()


def enabled():
    return bool(REPO and TOKEN and "/" in REPO)


def _req(method, path, payload=None):
    body = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(
        API + path,
        data=body,
        method=method,
        headers={
            "Authorization": "Bearer " + TOKEN,
            "Accept": "application/vnd.github+json",
            "Content-Type": "application/json",
            "User-Agent": "raufzen-craft-bot",
        },
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        raw = resp.read().decode("utf-8", "replace")
        return json.loads(raw) if raw.strip() else {}


def get(name):
    """Returns (data, sha) or (None, None)."""
    if not enabled():
        return None, None
    try:
        d = _req("GET", "/repos/%s/contents/%s?ref=%s" % (REPO, name, BRANCH))
        return json.loads(base64.b64decode(d["content"]).decode("utf-8")), d["sha"]
    except urllib.error.HTTPError as e:
        if e.code != 404:
            print("[store] get %s failed: HTTP %s" % (name, e.code), flush=True)
        return None, None
    except Exception as e:
        print("[store] get %s failed: %s" % (name, type(e).__name__), flush=True)
        return None, None


def put(name, data, message=None):
    """Create/update a file. Retries on sha conflicts."""
    if not enabled():
        return False
    for attempt in range(4):
        with _LOCK:
            _, sha = get(name)
            payload = {
                "message": message or "update %s" % name,
                "content": base64.b64encode(
                    json.dumps(data, indent=2, ensure_ascii=False).encode("utf-8")
                ).decode("ascii"),
                "branch": BRANCH,
            }
            if sha:
                payload["sha"] = sha
            try:
                _req("PUT", "/repos/%s/contents/%s" % (REPO, name), payload)
                return True
            except urllib.error.HTTPError as e:
                if e.code in (409, 422) and attempt < 3:
                    time.sleep(1.5)
                    continue
                print("[store] put %s failed: HTTP %s" % (name, e.code), flush=True)
                return False
            except Exception as e:
                print("[store] put %s failed: %s" % (name, type(e).__name__), flush=True)
                if attempt < 3:
                    time.sleep(2)
                    continue
                return False
    return False


if __name__ == "__main__":
    print("enabled:", enabled(), "repo:", REPO or "-", "branch:", BRANCH)
    obj, sha = get("pool.json")
    print("pool.json:", "missing" if obj is None else "%d accounts" % len(obj))
