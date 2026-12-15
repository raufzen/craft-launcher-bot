#!/usr/bin/env python3
"""Generate ONE fresh guest account and print it as a single JSON line.

Usage:  python3 gen_cli.py [IND|BD] [prefix]

On success prints:  GEN {"uid": "...", "password": "...", ...}
Exit code 0 on success, 1 otherwise.
"""

import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import guest_gen as G  # noqa: E402


def generate(region="IND", prefix="RAUFZEN", attempts=3):
    region = "BD" if str(region).upper() == "BD" else "IND"
    vc = None
    for attempt in range(1, attempts + 1):
        t0 = time.monotonic()
        try:
            if vc is None:
                vc = G._check_version(region)
            res = G.create_one_fast(region=region, custom_prefix=prefix,
                                    custom_bio="", vc=vc)
        except Exception as e:
            print("ERR attempt %d %s: %s" % (attempt, type(e).__name__, e),
                  file=sys.stderr, flush=True)
            res = None
        if isinstance(res, dict) and res.get("login_uid") and res.get("password"):
            return {
                "uid": str(res.get("login_uid")),
                "password": res.get("password"),
                "game_uid": str(res.get("game_uid") or ""),
                "nickname": res.get("nickname") or "",
                "region": region,
                "jwt": res.get("jwt_token") or "",
                "seconds": round(time.monotonic() - t0, 1),
            }
        print("ERR attempt %d returned %r" % (attempt, type(res).__name__),
              file=sys.stderr, flush=True)
    return None


def main():
    region = sys.argv[1] if len(sys.argv) > 1 else "IND"
    prefix = sys.argv[2] if len(sys.argv) > 2 else "RAUFZEN"
    acc = generate(region, prefix)
    if not acc:
        return 1
    print("GEN " + json.dumps(acc), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
