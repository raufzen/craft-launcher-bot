#!/usr/bin/env python3
"""Generate a batch of fresh guest accounts into a JSON pool file.

Usage:  python3 batch.py <target> [out_file] [region]

Appends to the file, so it can be re-run to top the pool up.
"""

import json
import os
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import guest_gen as G  # noqa: E402

LOCK = threading.Lock()


def load(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return []


def save(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    os.replace(tmp, path)


def main():
    target = int(sys.argv[1]) if len(sys.argv) > 1 else 300
    out = sys.argv[2] if len(sys.argv) > 2 else "pool_accounts.json"
    region = (sys.argv[3] if len(sys.argv) > 3 else "IND").upper()
    region = "BD" if region == "BD" else "IND"

    accounts = load(out)
    seen = {a["uid"] for a in accounts}
    have = len(accounts)
    print("POOL start have=%d target=%d" % (have, target), flush=True)
    if have >= target:
        print("POOL already full", flush=True)
        return 0

    vc = G._check_version(region)

    if os.environ.get("GEN_PROXY") == "1":
        try:
            G._start_proxy_harvester()
            t = time.time()
            while time.time() - t < 180 and len(G._FAST_PROXIES) < 40:
                time.sleep(5)
            print("PROXIES fast=%d elite=%d" % (
                len(G._FAST_PROXIES), len(G._ELITE_PROXIES)), flush=True)
        except Exception as e:
            print("PROXY-ERR %s: %s" % (type(e).__name__, e), flush=True)
    need = target - have
    workers = int(os.environ.get("GEN_WORKERS", "2"))
    done = 0
    fails = 0
    t0 = time.monotonic()

    delay = float(os.environ.get("GEN_DELAY", "0"))

    def task(_i):
        if delay:
            time.sleep(delay)
        for attempt in range(4):
            try:
                r = G.create_one_fast(region=region, custom_prefix="RX",
                                      custom_bio="", vc=vc)
            except Exception:
                r = None
            if isinstance(r, dict):
                uid = str(r.get("login_uid") or "")
                if uid and r.get("password"):
                    return {
                        "uid": uid,
                        "password": r["password"],
                        "game_uid": str(r.get("game_uid") or ""),
                        "nickname": r.get("nickname") or "",
                        "region": region,
                    }
            time.sleep(2 + attempt)
        return None

    with ThreadPoolExecutor(max_workers=workers) as ex:
        futures = [ex.submit(task, i) for i in range(need)]
        for fut in as_completed(futures):
            acc = fut.result()
            with LOCK:
                if acc and acc["uid"] not in seen:
                    seen.add(acc["uid"])
                    accounts.append(acc)
                    done += 1
                    save(out, accounts)
                else:
                    fails += 1
                if (done + fails) % 10 == 0:
                    dt = time.monotonic() - t0
                    print("POOL %d/%d (fail %d) %.0fs" % (
                        len(accounts), target, fails, dt), flush=True)

    dt = time.monotonic() - t0
    print("POOL done total=%d added=%d fail=%d in %.0fs" % (
        len(accounts), done, fails, dt), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
