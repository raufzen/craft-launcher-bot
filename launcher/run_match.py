#!/usr/bin/env python3
"""CLI wrapper around main.run().

Usage:  python3 run_match.py <uid> <password> <map_code|-> <seconds>

Why this file exists:
  * the OAuth host often resolves to an IP that is unreachable from mobile
    networks, so we probe the known IPs with a real request and pin a
    working one before the launcher runs;
  * if the login still fails (Garena sometimes drops the first request),
    the run is retried once on the next working IP.
"""

import asyncio
import json
import socket
import ssl
import sys
import time
import urllib.request

OAUTH_HOST = "100067.connect.garena.com"
# Known-good first; the rest are only tried when it does not answer.
FALLBACK_IPS = ["34.124.234.158", "43.205.19.48"]

PIN_IP = {"value": None}


def _doh_ips(host):
    try:
        url = "https://cloudflare-dns.com/dns-query?name=%s&type=A" % host
        req = urllib.request.Request(url, headers={"Accept": "application/dns-json"})
        with urllib.request.urlopen(req, timeout=6) as r:
            d = json.load(r)
        return [a["data"] for a in d.get("Answer", []) if a.get("type") == 1]
    except Exception:
        return []


def _oauth_probe(ip, timeout=8.0):
    """Real POST to the OAuth endpoint through `ip` — proves the path works."""
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    body = ("uid=probe&password=probe&response_type=token"
            "&client_type=2&client_id=100067")
    req = ("POST /oauth/guest/token/grant HTTP/1.1\r\n"
           "Host: %s\r\n"
           "User-Agent: GarenaMSDK/4.0.19P9\r\n"
           "Content-Type: application/x-www-form-urlencoded\r\n"
           "Content-Length: %d\r\n"
           "Connection: close\r\n\r\n%s" % (OAUTH_HOST, len(body), body))
    try:
        with socket.create_connection((ip, 443), timeout=timeout) as raw:
            with ctx.wrap_socket(raw, server_hostname=OAUTH_HOST) as s:
                s.settimeout(timeout)
                s.sendall(req.encode())
                return s.recv(64).startswith(b"HTTP/")
    except Exception:
        return False


def _install_pin():
    orig = socket.getaddrinfo

    def patched(host, port, *args, **kw):
        if host == OAUTH_HOST and PIN_IP["value"]:
            host = PIN_IP["value"]
        return orig(host, port, *args, **kw)

    socket.getaddrinfo = patched


def working_ips():
    candidates = list(FALLBACK_IPS)
    try:
        candidates += socket.gethostbyname_ex(OAUTH_HOST)[2]
    except Exception:
        pass
    candidates += _doh_ips(OAUTH_HOST)
    return [ip for ip in dict.fromkeys(candidates) if _oauth_probe(ip)]


class _Watcher:
    """Pass-through stdout that notices when the login fails."""

    def __init__(self, stream):
        self.stream = stream
        self.login_failed = False

    def write(self, s):
        if "login failed" in s:
            self.login_failed = True
        self.stream.write(s)

    def flush(self):
        self.stream.flush()


def _run_once(uid, pwd, code, secs):
    import main as launcher

    watcher = _Watcher(sys.stdout)
    real = sys.stdout
    sys.stdout = watcher
    try:
        asyncio.run(launcher.run(uid, pwd, code, secs))
    except KeyboardInterrupt:
        return "interrupted"
    except Exception as e:
        print("FATAL %s: %s" % (type(e).__name__, e), flush=True)
        return "error"
    finally:
        sys.stdout = real
    return "login_failed" if watcher.login_failed else "ok"


def main():
    if len(sys.argv) < 5:
        print("usage: run_match.py <uid> <password> <map_code|-> <seconds>")
        return 2

    uid, pwd, code, secs = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]
    if code in ("-", "default", "none", ""):
        code = ""
    try:
        secs = float(secs)
    except ValueError:
        secs = 60.0

    ips = working_ips()
    if not ips:
        print("PIN %s -> FAILED" % OAUTH_HOST, flush=True)
        print("FATAL OAuth host reachable nahi (network/ISP block)", flush=True)
        return 3

    _install_pin()
    for ip in ips[:2]:
        PIN_IP["value"] = ip
        for attempt in (1, 2):
            print("PIN %s -> %s (attempt %d)" % (OAUTH_HOST, ip, attempt), flush=True)
            result = _run_once(uid, pwd, code, secs)
            if result != "login_failed":
                return 0 if result == "ok" else 1
            print("RETRY login failed on %s" % ip, flush=True)
            time.sleep(5)

    print("FATAL login failed on all IPs", flush=True)
    return 1


if __name__ == "__main__":
    sys.exit(main())
