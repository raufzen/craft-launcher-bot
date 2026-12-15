#!/usr/bin/env python3
"""Slow, polite refill of the account pool.

Garena rate-limits guest registration per IP (~4 per fresh IP). This loop
keeps trying at a low rate, saves every success locally and pushes it to the
GitHub data repo so the Render bot can pick it up without a redeploy.

Usage: python3 refill.py [target_total] [region]
Env:   REFILL_DELAY (seconds between attempts, default 30)
       REFILL_MAX_FAILS (stop after this many consecutive fails, 0 = never, default 0)
"""

import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import guest_gen as G  # noqa: E402

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
POOL_PATH = os.path.join(BASE, "pool_accounts.json")

try:
    import store
except Exception:
    store = None


def log(msg):
    print("[%s] %s" % (time.strftime("%H:%M:%S"), msg), flush=True)


def load_pool():
    try:
        with open(POOL_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return []


def save_pool(pool):
    tmp = POOL_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(pool, f, indent=2, ensure_ascii=False)
    os.replace(tmp, POOL_PATH)


def merge_remote(pool):
    if not (store and store.enabled()):
        return pool
    remote, _ = store.get("pool.json")
    if isinstance(remote, list):
        known = {str(a.get("uid")) for a in pool}
        for acc in remote:
            uid = str((acc or {}).get("uid") or "")
            if uid and uid not in known:
                pool.append(acc)
                known.add(uid)
    return pool


def push(pool):
    if store and store.enabled():
        merged = merge_remote(list(pool))
        if len(merged) != len(pool):
            pool[:] = merged
            save_pool(pool)
        if store.put("pool.json", pool, message="refill: %d accounts" % len(pool)):
            log("remote pool updated (%d)" % len(pool))
        else:
            log("remote push FAILED")
    else:
        log("store disabled - local only")


def main():
    target = int(sys.argv[1]) if len(sys.argv) > 1 else 40
    region = (sys.argv[2] if len(sys.argv) > 2 else "IND").upper()
    delay = int(os.environ.get("REFILL_DELAY", "30"))
    max_fails = int(os.environ.get("REFILL_MAX_FAILS", "0"))

    pool = merge_remote(load_pool())
    save_pool(pool)
    log("refill start: have=%d target=%d region=%s delay=%ds" % (len(pool), target, region, delay))

    fails = 0
    while len(pool) < target:
        t0 = time.time()
        acc = None
        try:
            vc = G._check_version(region)
            acc = G.create_one_fast(region=region, custom_prefix="RX", vc=vc)
        except Exception as e:
            log("gen exception %s" % type(e).__name__)
        if isinstance(acc, dict) and acc.get("uid"):
            uid = str(acc["uid"])
            if any(str(a.get("uid")) == uid for a in pool):
                log("duplicate uid %s, skip" % uid)
                fails += 1
            else:
                acc.setdefault("region", region)
                pool.append(acc)
                save_pool(pool)
                fails = 0
                log("OK +1 uid=%s pool=%d/%d (%.1fs)" % (uid, len(pool), target, time.time() - t0))
                push(pool)
        else:
            fails += 1
            log("no account (fail streak %d, %.1fs)" % (fails, time.time() - t0))
            if max_fails and fails >= max_fails:
                log("max fails reached, stopping")
                break
        wait = delay if fails == 0 else min(delay * 2, 120)
        time.sleep(wait)

    log("refill done: pool=%d" % len(pool))
    push(pool)


if __name__ == "__main__":
    main()
