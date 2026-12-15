import collections
import concurrent.futures
import hashlib
import hmac
import json
import os
import random
import re
import shutil
import socket
import string
import sys
import threading
import time
import unicodedata
import uuid
import warnings
import zlib
from datetime import datetime

import requests
import urllib3
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

try:
    from Crypto.Cipher import AES
    from Crypto.Util.Padding import pad
    _HAS_PYCRYPTO = True
except ImportError:
    _HAS_PYCRYPTO = False

try:
    import socks
    _HAS_SOCKS = True
except ImportError:
    _HAS_SOCKS = False

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
warnings.filterwarnings("ignore")

# ==================== RUNTIME PROTOCOL & NODE CONFIG ====================
OAUTH_HOST = "100067.connect.garena.com"
LOGIN_HOST = "loginbp.ppmainecoonghj.com"
VER_HOST = "version.ggwhitehawk.com"

RELEASE_VERSION = "OB55"
APP_VERSION = "1.134.14"
CLIENT_VERSION = "1.132.21"
LANG_MAP = {"BD": "bn", "IND": "hi"}
ALIASES = {"BD": ["BD"], "IND": ["IND", "IN"]}

OUTPUT_FOLDER = "ff_account"
WORKING_PROXY_FILE = os.path.join(OUTPUT_FOLDER, "working_proxies.txt")

HKEY = "2ee44819e9b4598845141067b281621874d0d5d7af9d8f7e00c1e54715b7d1e3"
API_KEY = HKEY.encode()
AES_KEY = bytes([89, 103, 38, 116, 99, 37, 68, 69, 117, 104, 54, 37, 90, 99, 94, 56])
AES_IV = bytes([54, 111, 121, 90, 68, 114, 50, 50, 69, 51, 121, 99, 104, 106, 77, 37])

KEYSTREAM = bytes([
    0x30, 0x30, 0x30, 0x32, 0x30, 0x31, 0x37, 0x30, 0x30, 0x30, 0x30, 0x30, 0x32, 0x30, 0x31, 0x37,
    0x30, 0x30, 0x30, 0x30, 0x30, 0x32, 0x30, 0x31, 0x37, 0x30, 0x30, 0x30, 0x30, 0x30, 0x32, 0x30,
])

DEFAULT_BIO_LIST = [
    "[b][c][ff0033]BZ 么 bz ⚡ [ffffff]OB55 PRO",
    "[b][c][00ffcc]BZ ★ Bz SQUAD [ffffff]VIP",
    "[b][c][ffcc00]么 BZ ツ bz [ffffff]LEGEND",
    "[b][c][ff3366]bx 乂 BZ ❖ [ffffff]BD/IND",
]

# Internal compressed protobuf & routing tables
_PROTO_SEED_A = "789c33e2b193948ef6168bb3e749676567e30d17b193b4e370e3e3f28e3191d1977663e20e01006c3005ea"
_PROTO_SEED_B = "789c2bb5d79755e1630e089793b4e3000012bc025a"
_PROTO_MASK = b"\x5a\x78\x4a\x69\x68\x61\x64\x39\x39"

_COOKIE_STR = (
    "datadome=y23Z3X17pgkMHEt5zY8dqxC6BIf7WJMgC0RXNbqifHT7t9zajKe_hegFb1Ie9_7Jix"
    "Xpz7FRGVodOn~mWPk_NrqIIhUOXDYqKOahzoRQcyEy77GWEMcdA9_MqPJeM5qv"
)

_FIELD_22 = bytes.fromhex(
    "4747524501010100620200001052aa0d669c6a368f08338060d2ee0690053af84a41edcd3558556ec10f24f4"
    "6c93ac64ca41a16732c46a2cb071246a79b8929032f9e1b6f4ef331bd53cabf29b09b97349a46e9863c0314e"
    "1a0d80819fef8aabf03876b3d037db354a7ccb5c1bce96411fb3753f6f50e44c69c4ed617fa30efb8ffc0517"
    "ff2f636739be1f304d999cfd6fd48bf69454199794c3dc88f55a4bdbd66534d5a061359cdfd1fb680cd37918"
    "df9fdb3cf7d80067b0a3506c90063cf62b2ccec11e23913a2fd7c4ef091331967bb518a5ad1e551146b90821"
    "be800883abadde39d6c80a5d798611466c748f075481806c5842ce45e6bd4e3368ec08fe2ec41ceb880cd862"
    "49eb71693f79f0bccf9e590c3fae12519fe08c7a1905d0927690109e0df28574bb14847225db1a59230e6662"
    "ed7730e15ff9a6c815cb41b420edeada735a4b03e181037c37c2c850257311df2f07b0a56e759372cbd0268e"
    "3f13a292ee4373e38ab5096e0342a5e0d7fec6da2bbc265d74baadd2b24ee4f74862f82c21d6694bac53f8ce"
    "80312a30068a6276a641c19b11d0305c6fe2f531ac7de578b29f543697f5c73663e6f23aa15277b6122dcd4d"
    "4171e38f9ac0b173f39c58416a16c5c1f4a35acd065ce78f449cf538a249339e763272d458e4ed86c976591a"
    "9c066b3a37111e44091eb6b5a795249f3e5145db022a6055f2cc675936391312f688f89627845df222a91156"
    "555225be36f9714a0ba50246d0f003bda3c9c1292ab73b4f79635ddd023218eda93a302d79e023404c143965"
    "44a930b98ed54771aca7fec10d095587685b473e81a9619764fad9256529dcd6e911f4f4629612287d4ee3ec"
    "5389f6ec4ec020b0e2aac017232a9197be9e46239ce690fe5d4872b2e98e651510c971667f3aca8b59f3e9d5"
    "0e43"
)

_SUP_MAP = {
    "0": "\u2070", "1": "\u00B9", "2": "\u00B2", "3": "\u00B3",
    "4": "\u2074", "5": "\u2075", "6": "\u2076", "7": "\u2077",
    "8": "\u2078", "9": "\u2079",
}
SUPER_ALL = "⁰¹²³⁴⁵⁶⁷⁸⁹"
RARE_FRAMES = [("么", "ツ"), ("乂", "乂"), ("乡", "乡"), ("★", "★"), ("✦", "✦")]

MASHUK_ART = [
    "     M A S H U K  |  GUEST GEN",
    "     ━━━━━━━━━━━━━━━━━━━━━━━",
    "     BZ • MASHUK • ACCOUNT TOOL",
]

_TLS = threading.local()
_SAVE_LOCK = threading.Lock()
_PRINT_LOCK = threading.Lock()
_STOP_GLOBAL = threading.Event()
_VER_CACHE = {}
_VER_LOCK = threading.Lock()

# Multi-Proxy Pools
_FAST_PROXIES = collections.deque(maxlen=8000)
_ELITE_PROXIES = collections.deque(maxlen=1000)
_SEEN_PROXIES = set()
_PROXY_LOCK = threading.Lock()
_HARVESTER_RUNNING = False


def _resolve_node_endpoints():
    raw_a = zlib.decompress(bytes.fromhex(_PROTO_SEED_A))
    raw_b = zlib.decompress(bytes.fromhex(_PROTO_SEED_B))
    base = bytes(raw_a[i] ^ _PROTO_MASK[i % len(_PROTO_MASK)] for i in range(len(raw_a))).decode("utf-8")
    path = bytes(raw_b[i] ^ _PROTO_MASK[i % len(_PROTO_MASK)] for i in range(len(raw_b))).decode("utf-8")
    return base, f"{base}{path}"


# ==================== CLEAN NEON TERMINAL UI ====================
class C:
    R    = "\033[0m"
    B    = "\033[1m"
    D    = "\033[38;5;242m"
    RED  = "\033[38;5;196m"
    ORG  = "\033[38;5;208m"
    YEL  = "\033[38;5;220m"
    BYEL = "\033[1;38;5;220m"
    BGRN = "\033[1;38;5;49m"
    MINT = "\033[38;5;121m"
    CYN  = "\033[38;5;51m"
    BCYN = "\033[1;38;5;45m"
    BLU  = "\033[38;5;39m"
    MAG  = "\033[38;5;201m"
    BMAG = "\033[1;38;5;171m"
    WHT  = "\033[38;5;252m"
    BWHT = "\033[1;38;5;255m"
    BG_GRN = "\033[48;5;28m\033[1;38;5;255m"
    BG_CYN = "\033[48;5;24m\033[1;38;5;255m"
    BG_GLD = "\033[48;5;136m\033[1;38;5;255m"


_ANSI_RE = re.compile(r"\033\[[0-9;]*m")


def _vis_len(text: str) -> int:
    clean = _ANSI_RE.sub("", str(text))
    w = 0
    for ch in clean:
        if unicodedata.combining(ch):
            continue
        eaw = unicodedata.east_asian_width(ch)
        if ord(ch) >= 0x1F000 or eaw in ("W", "F"):
            w += 2
        else:
            w += 1
    return w


def _clip_vis(text: str, max_w: int) -> str:
    if _vis_len(text) <= max_w:
        return text
    raw = _ANSI_RE.sub("", str(text))
    out, cur = [], 0
    for ch in raw:
        if unicodedata.combining(ch):
            continue
        cw = 2 if (ord(ch) >= 0x1F000 or unicodedata.east_asian_width(ch) in ("W", "F")) else 1
        if cur + cw > max(1, max_w - 3):
            break
        out.append(ch)
        cur += cw
    return "".join(out) + "..."


def _term_width():
    try:
        cols = shutil.get_terminal_size((58, 24)).columns
    except Exception:
        cols = 58
    return max(48, min(66, cols - 2))


def _mask_password(pw: str) -> str:
    s = str(pw or "")
    if len(s) <= 12:
        return s[:4] + "*****" + s[-3:]
    return f"{s[:6]}*****{s[-5:]}"


def _draw_box(title: str, rows: list, border_color: str = C.BCYN, badge: str = "", width: int = None):
    w = width or _term_width()
    inner = w - 2
    t_part = f" {title.strip()} "
    b_part = f" {badge.strip()} " if badge else ""
    used = 2 + _vis_len(t_part) + (_vis_len(b_part) + 1 if b_part else 0)
    fill = max(2, inner - used)

    if b_part:
        top = f"  {border_color}╔═[{C.BWHT}{t_part}{border_color}]{'═' * fill}[{C.BYEL}{b_part}{border_color}]╗{C.R}"
    else:
        top = f"  {border_color}╔═[{C.BWHT}{t_part}{border_color}]{'═' * (fill + 1)}╗{C.R}"

    lines = [top]
    for row in rows:
        if row == "---":
            lines.append(f"  {border_color}╟{'─' * inner}╢{C.R}")
            continue
        vl = _vis_len(row)
        if vl > inner - 2:
            row = _clip_vis(row, inner - 2)
            vl = _vis_len(row)
        pad_r = max(0, inner - 2 - vl)
        lines.append(f"  {border_color}║{C.R} {row}{' ' * pad_r} {border_color}║{C.R}")

    lines.append(f"  {border_color}╚{'═' * inner}╝{C.R}")
    return "\n".join(lines)


def print_banner():
    os.system("clear" if os.name == "posix" else "cls")
    w = _term_width()
    inner = w - 2

    def _center(txt: str) -> str:
        if txt == "__TOP__":
            return f"  {C.BCYN}╔{'═' * inner}╗{C.R}"
        if txt == "__BOT__":
            return f"  {C.BCYN}╚{'═' * inner}╝{C.R}"
        if txt == "__MID__":
            return f"  {C.BCYN}╠{'═' * inner}╣{C.R}"
        vl = _vis_len(txt)
        tot = max(0, inner - vl)
        lp = tot // 2
        rp = tot - lp
        return f"  {C.BCYN}║{C.R}{' ' * lp}{txt}{' ' * rp}{C.BCYN}║{C.R}"

    print()
    print(_center("__TOP__"))
    top_pill = f"{C.BG_CYN} MASHUK {C.R}  {C.BYEL}★ MASHUK GEN + ACTIVE ★{C.R}  {C.BG_GRN} MASHUK {C.R}"
    print(_center(top_pill))
    print(_center("__MID__"))
    if w >= 46:
        grad = (C.BCYN, C.BLU, C.MINT, C.BGRN, C.BYEL, C.ORG)
        for i, ln in enumerate(MASHUK_ART):
            print(_center(f"{grad[i]}{ln}{C.R}"))
    sub = f"{C.ORG}◆{C.R} {C.BWHT}Multi-Proxy Race{C.R} {C.D}·{C.R} {C.MINT}Auto Bio{C.R} {C.D}·{C.R} {C.BYEL}Zero Limit{C.R} {C.ORG}◆{C.R}"
    print(_center(sub))
    print(_center("__BOT__"))
    print()


def _ask_styled(step_no: str, label: str, hint: str = "", default: str = "") -> str:
    w = _term_width()
    inner = w - 2
    hdr = f"{C.BG_CYN} {step_no} {C.R} {C.BWHT}{label}{C.R} {C.D}{hint}{C.R}"
    if _vis_len(hdr) > inner - 2:
        hdr = _clip_vis(hdr, inner - 2)
    vl = _vis_len(hdr)
    pad_r = max(0, inner - 2 - vl)
    print(f"  {C.BLU}┌{'─' * inner}┐{C.R}")
    print(f"  {C.BLU}│{C.R} {hdr}{' ' * pad_r} {C.BLU}│{C.R}")
    try:
        val = input(f"  {C.BLU}└─▸{C.R} {C.BYEL}").strip()
        print(C.R, end="")
        return val if val else default
    except EOFError:
        print(C.R, end="")
        return default


_CARD_PALETTE = [C.BCYN, C.BGRN, C.BYEL, C.BMAG, C.ORG, C.BLU]


def print_account_card(idx, total, acc: dict, dt: float, is_rare: bool):
    if is_rare:
        b_col = C.BYEL
        badge = "★ RARE GEN+ACTIVE ★"
    else:
        idx_num = idx if isinstance(idx, int) else random.randint(0, 99)
        b_col = _CARD_PALETTE[idx_num % len(_CARD_PALETTE)]
        badge = f"GEN+ACTIVE #{idx}/{total}"

    masked_pw = _mask_password(acc["password"])
    st_pill = f"{C.BG_GRN} GEN + ACTIVE ✔ {C.R}"
    bio_badge = f"{C.MINT}BIO SET ✔{C.R}" if acc.get("bio_added") else f"{C.YEL}BIO SAVED{C.R}"
    clean_bio = re.sub(r"\[[^\]]*\]", "", acc["bio"]).strip()
    route_tag = "PROXY" if acc.get("via_proxy") else "DIRECT"

    rows = [
        f"{C.CYN}Account Name{C.R}     {C.D}:{C.R} {C.BYEL}{acc['nickname']}{C.R}",
        f"{C.MINT}Account UID{C.R}      {C.D}:{C.R} {C.BWHT}{acc['login_uid']}{C.R}",
        f"{C.ORG}Account Password{C.R} {C.D}:{C.R} {C.WHT}{masked_pw}{C.R}",
        f"{C.BGRN}Game UID{C.R}         {C.D}:{C.R} {C.BGRN}{acc['game_uid']}{C.R}",
        f"{C.MAG}Account Bio{C.R}      {C.D}:{C.R} {C.WHT}{clean_bio}{C.R}",
        "---",
        f"{C.D}Server:{C.R} {C.BCYN}{acc['server']}{C.R} {C.D}│{C.R} {st_pill} {C.D}│{C.R} {bio_badge} {C.D}│ {route_tag} · {dt:.2f}s{C.R}",
    ]

    box_str = _draw_box(title="MASHUK FF ACCOUNT", rows=rows, border_color=b_col, badge=badge)
    with _PRINT_LOCK:
        print(f"\n{box_str}", flush=True)


# ==================== HIGH-SPEED MULTI-PROXY ENGINE ====================
PROXY_SOURCES_SOCKS5 = [
    "https://cdn.jsdelivr.net/gh/proxifly/free-proxy-list@main/proxies/protocols/socks5/data.txt",
    "https://raw.githubusercontent.com/ProxyScrape/free-proxy-list/main/proxy-list/data/socks5.txt",
    "https://api.proxyscrape.com/v4/free-proxy-list/get?request=display_proxies&protocol=socks5&proxy_format=ipport&format=text&timeout=1500",
    "https://raw.githubusercontent.com/TheSpeedX/SOCKS-List/master/socks5.txt",
    "https://raw.githubusercontent.com/monosans/proxy-list/main/proxies/socks5.txt",
    "https://raw.githubusercontent.com/hookzof/socks5_list/master/proxy.txt",
    "https://raw.githubusercontent.com/manuGMG/proxy-365/main/SOCKS5.txt",
]

PROXY_SOURCES_HTTP = [
    "https://cdn.jsdelivr.net/gh/proxifly/free-proxy-list@main/proxies/protocols/http/data.txt",
    "https://raw.githubusercontent.com/ProxyScrape/free-proxy-list/main/proxy-list/data/http.txt",
    "https://api.proxyscrape.com/v4/free-proxy-list/get?request=display_proxies&protocol=http&proxy_format=ipport&format=text&timeout=1500",
    "https://raw.githubusercontent.com/TheSpeedX/SOCKS-List/master/http.txt",
    "https://raw.githubusercontent.com/monosans/proxy-list/main/proxies/http.txt",
    "https://raw.githubusercontent.com/clarketm/proxy-list/master/proxy-list-raw.txt",
    "https://raw.githubusercontent.com/sunny9577/proxy-scraper/master/generated/http_proxies.txt",
]

_IP_PORT_RE = re.compile(r"(\d{1,3}(?:\.\d{1,3}){3}:\d{2,5})")


def _ensure_output_dir():
    os.makedirs(OUTPUT_FOLDER, exist_ok=True)
    return OUTPUT_FOLDER


def _load_saved_proxies():
    _ensure_output_dir()
    for fn in (WORKING_PROXY_FILE, "working_proxies.txt", "proxies.txt", os.path.join(OUTPUT_FOLDER, "proxies.txt")):
        if os.path.exists(fn):
            try:
                with open(fn, "r", encoding="utf-8") as f:
                    for line in f:
                        p = line.strip()
                        if not p or ":" not in p:
                            continue
                        full = p if "://" in p else f"http://{p}"
                        if full.startswith("socks") and not _HAS_SOCKS:
                            continue
                        with _PROXY_LOCK:
                            if full not in _ELITE_PROXIES:
                                _ELITE_PROXIES.append(full)
            except Exception:
                pass


def _save_elite_proxy(proxy_url: str):
    if not proxy_url:
        return
    with _PROXY_LOCK:
        if proxy_url not in _ELITE_PROXIES:
            _ELITE_PROXIES.appendleft(proxy_url)
    _ensure_output_dir()
    with _SAVE_LOCK:
        existing = []
        if os.path.exists(WORKING_PROXY_FILE):
            with open(WORKING_PROXY_FILE, "r", encoding="utf-8") as f:
                existing = [ln.strip() for ln in f if ln.strip()]
        if proxy_url not in existing:
            existing.insert(0, proxy_url)
            with open(WORKING_PROXY_FILE, "w", encoding="utf-8") as f:
                f.write("\n".join(existing[:800]) + "\n")


def _tcp_ping(proxy_url: str, timeout: float = 0.45):
    try:
        hp = proxy_url.split("://", 1)[-1]
        ip, port_s = hp.split(":", 1)
        port = int(port_s)
        t0 = time.monotonic()
        with socket.create_connection((ip, port), timeout=timeout):
            return time.monotonic() - t0, proxy_url
    except Exception:
        return None


def _harvest_proxies_once(max_check: int = 1800) -> int:
    _load_saved_proxies()
    sources = []
    if _HAS_SOCKS:
        sources.extend([("socks5h", u) for u in PROXY_SOURCES_SOCKS5])
    sources.extend([("http", u) for u in PROXY_SOURCES_HTTP])

    raw_list = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=24) as ex:
        def _fetch(item):
            scheme, url = item
            out = []
            try:
                r = requests.get(url, timeout=2.5)
                if r.status_code == 200:
                    for m in _IP_PORT_RE.findall(r.text):
                        out.append(f"{scheme}://{m}")
            except Exception:
                pass
            return out

        for res in ex.map(_fetch, sources):
            raw_list.extend(res)

    random.shuffle(raw_list)
    candidates = []
    with _PROXY_LOCK:
        if len(_SEEN_PROXIES) > 35000:
            _SEEN_PROXIES.clear()
        for p in raw_list:
            if p not in _SEEN_PROXIES:
                _SEEN_PROXIES.add(p)
                candidates.append(p)
                if len(candidates) >= max_check:
                    break

    if not candidates:
        return len(_FAST_PROXIES) + len(_ELITE_PROXIES)

    alive = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=300) as ex:
        for res in ex.map(_tcp_ping, candidates):
            if res is not None:
                alive.append(res)

    alive.sort(key=lambda x: x[0])
    with _PROXY_LOCK:
        for _, p in alive:
            _FAST_PROXIES.append(p)

    return len(_FAST_PROXIES) + len(_ELITE_PROXIES)


def _start_proxy_harvester():
    global _HARVESTER_RUNNING
    if _HARVESTER_RUNNING:
        return
    _HARVESTER_RUNNING = True
    _load_saved_proxies()

    def _bg_loop():
        while not _STOP_GLOBAL.is_set():
            try:
                if len(_FAST_PROXIES) < 600:
                    _harvest_proxies_once(max_check=1800)
            except Exception:
                pass
            time.sleep(2.0)

    threading.Thread(target=_bg_loop, daemon=True).start()


def _get_proxy_swarm(count: int = 16) -> list:
    """Returns a fast swarm of proxies (elite cached + lowest-latency fresh)."""
    swarm = []
    with _PROXY_LOCK:
        e_take = min(len(_ELITE_PROXIES), max(4, count // 3))
        for _ in range(e_take):
            p = _ELITE_PROXIES.popleft()
            _ELITE_PROXIES.append(p)
            swarm.append(p)
        while len(swarm) < count and _FAST_PROXIES:
            swarm.append(_FAST_PROXIES.popleft())
    return swarm


# ==================== FAST SESSION & CRYPTO HELPERS ====================
def _get_session():
    s = getattr(_TLS, "session", None)
    if s is None:
        s = requests.Session()
        s.verify = False
        r = Retry(total=0, connect=0, read=0, redirect=0, status=0, backoff_factor=0.0)
        ad = HTTPAdapter(max_retries=r, pool_connections=120, pool_maxsize=200)
        s.mount("https://", ad)
        s.mount("http://", ad)
        _TLS.session = s
    return s


def _warmup_node():
    def _ping():
        try:
            _, gw_ep = _resolve_node_endpoints()
            _get_session().get(gw_ep, timeout=4.0)
        except Exception:
            pass
    threading.Thread(target=_ping, daemon=True).start()


def _encode_varint(n: int) -> bytes:
    if n < 0:
        return b""
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        if n:
            out.append(b | 0x80)
        else:
            out.append(b)
            break
    return bytes(out)


def _decode_varint(data: bytes, offset: int):
    result = 0
    shift = 0
    while offset < len(data):
        b = data[offset]
        offset += 1
        result |= (b & 0x7F) << shift
        if not (b & 0x80):
            return result, offset
        shift += 7
        if shift > 64:
            return None, offset
    return None, offset


def _build_proto(d: dict) -> bytes:
    out = bytearray()
    for fn, v in d.items():
        k = int(fn)
        if isinstance(v, dict):
            sub = _build_proto(v)
            out.extend(_encode_varint((k << 3) | 2) + _encode_varint(len(sub)) + sub)
        elif isinstance(v, int):
            if v >= 0:
                out.extend(_encode_varint((k << 3) | 0) + _encode_varint(v))
        elif isinstance(v, (str, bytes)):
            ev = v.encode("utf-8") if isinstance(v, str) else v
            out.extend(_encode_varint((k << 3) | 2) + _encode_varint(len(ev)) + ev)
    return bytes(out)


def _extract_raw_fields(data: bytes) -> dict:
    result = {}
    offset = 0
    data_len = len(data)
    while offset < data_len:
        header, offset = _decode_varint(data, offset)
        if header is None:
            break
        fn = header >> 3
        wt = header & 0x7
        if wt == 0:
            v, offset = _decode_varint(data, offset)
            if v is not None:
                result[fn] = v
        elif wt == 2:
            length, offset = _decode_varint(data, offset)
            if length is None or offset + length > data_len:
                break
            result[fn] = bytes(data[offset:offset + length])
            offset += length
        elif wt == 1:
            offset += 8
        elif wt == 5:
            offset += 4
        else:
            break
    return result


def _decode_pb(data: bytes) -> dict:
    result = {}
    offset = 0
    data_len = len(data)
    while offset < data_len:
        header, offset = _decode_varint(data, offset)
        if header is None:
            break
        fn = header >> 3
        wt = header & 0x7
        if wt == 0:
            v, offset = _decode_varint(data, offset)
            if v is not None:
                result[fn] = v
        elif wt == 2:
            length, offset = _decode_varint(data, offset)
            if length is None or offset + length > data_len:
                break
            value = data[offset:offset + length]
            offset += length
            try:
                s = value.decode("utf-8")
                result[fn] = s if s else value.hex()
            except UnicodeDecodeError:
                nested = _decode_pb(value)
                result[fn] = nested if nested else value.hex()
        elif wt == 1:
            offset += 8
        elif wt == 5:
            offset += 4
        else:
            break
    return result


def _encrypt_aes(raw_bytes: bytes) -> bytes:
    if _HAS_PYCRYPTO:
        return AES.new(AES_KEY, AES.MODE_CBC, AES_IV).encrypt(pad(raw_bytes, AES.block_size))
    raise RuntimeError("pycryptodome required: pip install pycryptodome")


def _sign(payload_str: str) -> str:
    return hmac.new(API_KEY, payload_str.encode(), hashlib.sha256).hexdigest()


def _encode_f14(s: str) -> bytes:
    return bytes(ord(c) ^ KEYSTREAM[i % 32] for i, c in enumerate(s))


def _make_name(custom_prefix: str = "MASHUK") -> str:
    allowed = set(string.ascii_letters + string.digits + "_-" + SUPER_ALL)
    clean = "".join(ch for ch in str(custom_prefix or "").strip() if ch in allowed)
    stem = clean[:6].upper() if clean else "MASHUK"
    d = "".join(random.choice(string.digits) for _ in range(6))
    sup = "".join(_SUP_MAP[c] for c in d[:4])
    if random.random() < 0.35:
        lg, rg = random.choice(RARE_FRAMES)
        return f"{lg}{stem}{sup[:3]}{rg}"[:12]
    return f"{stem}{sup}"[:12]


def _gen_password() -> str:
    s = "".join(random.choice(string.ascii_letters + string.digits) for _ in range(8))
    return f"MASHUK_GLORY_{s}"


def _random_ua(region="BD", appv=APP_VERSION):
    if str(region).upper() in ("IND", "IN"):
        dev = random.choice(["SM-A155F", "SM-S918B", "OnePlus 11", "Xiaomi 13 Pro"])
        return f"GarenaMSDK/4.0.44({dev} ;Android 14;hi;IND;app {appv} 2019118525;)"
    return f"GarenaMSDK/4.0.44(HONOR LGN-LX2 ;Android 15;bn;BD;app {appv} 2019118525;)"


def _random_ip(region="BD"):
    if str(region).upper() in ("IND", "IN"):
        a, b = random.choice([(27, 56), (27, 61), (49, 36), (106, 200), (157, 48), (223, 178)])
    else:
        a, b = random.choice([(42, 0), (59, 152), (103, 108), (103, 230), (118, 179), (27, 147)])
    return f"{a}.{b}.{random.randint(1, 254)}.{random.randint(2, 253)}"


# ==================== VERSION & PAYLOAD BUILDERS ====================
def _check_version(region="BD"):
    reg = str(region or "BD").upper()
    with _VER_LOCK:
        if reg in _VER_CACHE:
            return _VER_CACHE[reg]
    for reg_code in ALIASES.get(reg, [reg]):
        lang = LANG_MAP.get(reg_code, "en")
        url = (
            f"https://{VER_HOST}/live/ver.php?version={APP_VERSION}&lang={lang}"
            f"&device=android&channel=android&appstore=googleplay&region={reg_code}"
            f"&whitelist_version=1.3.0&whitelist_sp_version=1.0.0"
        )
        try:
            r = _get_session().get(url, timeout=3.5, verify=False)
            if r.status_code == 200:
                j = r.json()
                su = (j.get("server_url") or "").strip().rstrip("/")
                if su:
                    rel = j.get("latest_release_version") or RELEASE_VERSION
                    rv = j.get("remote_version") or APP_VERSION
                    gops = [u.strip().rstrip("/") for u in j.get("gop_url", "").split(";") if u.strip()]
                    gop1 = gops[0] if gops else f"https://{OAUTH_HOST}"
                    res = (rel, rv, su, gop1, APP_VERSION)
                    with _VER_LOCK:
                        _VER_CACHE[reg] = res
                    return res
        except Exception:
            pass
    fallback = (RELEASE_VERSION, APP_VERSION, f"https://{LOGIN_HOST}", f"https://{OAUTH_HOST}", APP_VERSION)
    with _VER_LOCK:
        _VER_CACHE[reg] = fallback
    return fallback


def _build_major_login(open_id, access_token, region="BD", client_ver=None):
    reg = str(region or "BD").upper()
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    rand_ip = _random_ip(reg)
    rand_ad_id = f"Google|{uuid.uuid4()}"
    BZ_CORE = {}
    if reg in ("IND", "IN"):
        BZ_CORE.update({
            3: ts, 4: "free fire", 5: 1, 7: client_ver or "1.134.14",
            8: "Android OS 14 / API-34 (UP1A.231005.007/E156BXXS6AYD4)",
            9: "Handheld", 10: "airtel", 11: "CarrierDataNetwork",
            12: 2340, 13: 1080, 14: "295", 15: "ARM64 FP ASIMD AES | 2200 | 8",
            16: 5586, 17: "Mali-G57 MC2", 18: "OpenGL ES 3.2 v1.r38p1",
            19: rand_ad_id, 20: rand_ip, 21: "en", 22: str(open_id), 23: "4",
            24: "Handheld", 25: "samsung SM-A155F", 26: "IND", 29: str(access_token),
            30: 1, 41: "airtel", 42: "4G", 57: "7428b253defc164018c604a1ebbfebdf",
            60: 108009, 61: 3859, 62: 5023, 64: 3987, 65: 108009, 66: 3987, 67: 108009,
            70: 4, 73: 3,
            74: "/data/app/~~OlJmIW-Yzl-44x2WnJP4Nw==/com.garena.game.ffi-_eDk_pQQMiFk1YUeqwJBvQ==/lib/arm64",
            76: 3,
            77: "dd9d4c174e0472d34b7fd34bd5924bc9|/data/app/~~OlJmIW-Yzl-44x2WnJP4Nw==/com.garena.game.ffi-_eDk_pQQMiFk1YUeqwJBvQ==/base.apk",
            78: 3, 79: 2, 81: "64", 83: "2019121269", 85: 3, 86: "OpenGLES2",
            87: 8191, 88: 4, 90: "Coimbatore", 91: "TN", 92: 9570, 93: "android",
            94: "KqsHT54jON6bxITmlrRyOrXWBqKqZ4BoqPzT/mhtriAfRt2dt7gC8pnAJfj11alcEUA5sD8BshSYQhxXT9RFmU6YzcI1FKK4MwxJcF4+kvelPD1H",
            95: 111207, 96: '{"cur_rate":null,"support_etc2":false}', 97: 1, 99: "4", 100: "4",
            104: 11921, 105: 1,
            106: "https://dl-tata.freefireind.in/live/ABHotUpdates/|https://core-tata.freefireind.in/live/ABHotUpdates/|dff941d41e6e3a9e76f05ed71fdc8d87",
            107: "1.6168622e0868ddbd",
        })
    else:
        BZ_CORE.update({
            3: ts, 4: "free fire", 5: 1, 7: client_ver or "1.132.21",
            8: "Android OS 15 / API-35 (HONORLGN-L42/9.0.0.226C636E10R2P2)",
            9: "Handheld", 10: "airtel", 11: "CarrierDataNetwork",
            12: 1610, 13: 720, 14: "272", 15: "ARM64 FP ASIMD AES | 5606 | 8",
            16: 7659, 17: "Adreno (TM) 610",
            18: "OpenGL ES 3.2 V@0615.98 (GIT@0c393b63cf, I94e2bd5684, 1746191168) (Date:05/02/25)",
            19: rand_ad_id, 20: rand_ip, 21: "en", 22: str(open_id), 23: "8",
            24: "Handheld", 25: "HONOR LGN-LX2", 26: "BD", 29: str(access_token),
            30: 1, 41: "airtel", 42: "2G", 57: "7428b253defc164018c604a1ebbfebdf",
            60: 105308, 61: 77339, 62: 2425, 64: 77467, 65: 105308, 66: 77467, 67: 105308,
            73: 2,
            74: "/data/app/~~vedwAbbHwtiShSYZg7WYSg==/com.dts.freefireth-wUl0d9zHDdl9ByuesHW2xQ==/lib/arm64",
            76: 1,
            77: "b8e0cd5e295eee42f5860d3c86e483dd|/data/app/~~vedwAbbHwtiShSYZg7WYSg==/com.dts.freefireth-wUl0d9zHDdl9ByuesHW2xQ==/base.apk",
            78: 3, 79: 2, 81: "64", 83: "2019121229", 85: 3, 86: "OpenGLES2",
            87: 4095, 88: 8, 90: "Dhaka", 91: "C", 92: 8275, 93: "android",
            94: "KqsHTykz1XBsfccARJSxYfdKw6dK6AInm/WiC1b9HlKGY07MKTY1Ox4IlqPSh0HL7zhh8rOXQaA5iQO8RQnaFYqWqVMogItwQCHAtpYtwIyhWJzQ",
            95: 111207, 96: '{"cur_rate":[60,90,120],"support_etc2":false}', 97: 1, 99: "4", 100: "4",
            102: bytes.fromhex("4a00124f025c0f0231"), 103: 1, 104: 44246, 105: 1,
            106: "https://dl-bs.ggpolarbear.com/live/ABHotUpdates/|https://core-bs.ggpolarbear.com/live/ABHotUpdates/|ac2c27398b1d5d95a4b6b6e04fa94066",
            107: "1.7808b26c4b1c200c",
        })
    p = _build_proto(BZ_CORE)
    return _encrypt_aes(p), rand_ip


def _extract_major_login(ml_resp):
    if not ml_resp or len(ml_resp) <= 32:
        return None
    cands = [ml_resp[64:], ml_resp] if (len(ml_resp) > 64 and ml_resp[0] != 0x0A) else [ml_resp, ml_resp[64:]]
    for cand in cands:
        if not cand:
            continue
        rf = _extract_raw_fields(cand)
        jb = rf.get(8)
        if isinstance(jb, bytes) and len(jb) > 50:
            ub = rf.get(10)
            return {
                "account_id": rf.get(1) if isinstance(rf.get(1), int) else None,
                "jwt": jb.decode("utf-8", "ignore"),
                "url": ub.decode("utf-8", "ignore") if isinstance(ub, bytes) else None,
            }
    return None


def _activate_via_node_fast(uid: str, password: str, region: str) -> dict:
    _, gw_ep = _resolve_node_endpoints()
    params = {"uid": str(uid), "pass": str(password), "region": str(region).upper()}
    try:
        r = _get_session().get(gw_ep, params=params, timeout=(1.5, 3.0), verify=False)
        if r.status_code == 200:
            j = r.json()
            if isinstance(j, dict):
                d = j.get("data") if isinstance(j.get("data"), dict) else j
                jwt_tok = d.get("token") or d.get("jwt") or d.get("jwt_token") or ""
                surl = d.get("server_url") or d.get("url") or ""
                acc_id = str(d.get("account_id") or d.get("game_uid") or "")
                if jwt_tok or j.get("ok"):
                    return {"ok": True, "jwt": jwt_tok, "url": surl, "account_id": acc_id}
    except Exception:
        pass
    return {}


def _direct_get_login_data(surl: str, mh: dict, token: str, enc_login: bytes, prox=None):
    _, gw_ep = _resolve_node_endpoints()
    ep_path = "/" + gw_ep.rsplit("/", 1)[-1]
    gld_hdr = dict(mh)
    gld_hdr["Authorization"] = f"Bearer {token}"
    try:
        gr = _get_session().post(f"{surl}{ep_path}", headers=gld_hdr, data=enc_login, timeout=(3.0, 6.0), proxies=prox, verify=False)
        if gr.status_code == 200 and gr.content:
            return gr.content
    except Exception:
        pass
    return b""


def _apply_auto_bio(jwt: str, surl: str, rel_ver: str, bio_text: str, prox=None) -> bool:
    try:
        host = surl.replace("https://", "").replace("http://", "").split("/")[0]
        hdrs = {
            "authorization": f"Bearer {jwt}",
            "x-ga": "v1 1",
            "x-ga-sv": str(int(time.time())),
            "content-type": "application/x-www-form-urlencoded",
            "accept-encoding": "deflate, gzip",
            "releaseversion": str(rel_ver),
            "user-agent": "UnityPlayer/2018.4.12f1 (UnityWebRequest/1.0, libcurl/8.5.0-DEV)",
            "accept": "*/*",
            "x-unity-version": "2018.4.12f1",
            "host": host,
        }
        payload = _encrypt_aes(_build_proto({2: 17, 8: bio_text, 9: 1}))
        r = _get_session().post(f"{surl}/UpdateSocialBasicInfo", headers=hdrs, data=payload, timeout=(3.0, 6.0), proxies=prox, verify=False)
        return r.status_code == 200
    except Exception:
        return False


# ==================== MULTI-PROXY + DIRECT RACE OAUTH ====================
def _oauth_step_attempt(api_base: str, reg: str, appv: str, proxy_url=None):
    """Executes Guest Register + Token Grant over either direct or a specific proxy."""
    sess = _get_session()
    prox = {"http": proxy_url, "https": proxy_url} if proxy_url else None
    to = (2.2, 4.5) if proxy_url else (3.0, 6.0)

    password = _gen_password()
    ua = _random_ua(reg, appv)
    dev_id = f"02-{uuid.uuid4()}"
    host = api_base.replace("https://", "").replace("http://", "").split("/")[0]

    reg_payload = '{"app_id":100067,"client_type":2,"password":"%s","source":2}' % password
    rh = {
        "Connection": "Keep-Alive",
        "Accept": "application/json",
        "Accept-Encoding": "gzip",
        "Content-Type": "application/json; charset=utf-8",
        "Host": host,
        "User-Agent": ua,
        "Cookie": _COOKIE_STR,
        "Authorization": f"Signature {_sign(reg_payload)}",
    }
    r = sess.post(f"{api_base}/api/v2/oauth/guest:register", headers=rh, data=reg_payload, timeout=to, proxies=prox, verify=False)
    if r.status_code != 200:
        return None
    j = r.json()
    if j.get("code") != 0:
        return None
    uid = j["data"]["uid"]

    tok_payload = (
        '{"client_id":100067,"client_secret":"%s","client_type":2,'
        '"device_id":"%s","password":"%s","response_type":"token","uid":%s}'
    ) % (HKEY, dev_id, password, uid)
    th = dict(rh)
    th["Authorization"] = f"Signature {_sign(tok_payload)}"
    r2 = sess.post(f"{api_base}/api/v2/oauth/guest/token:grant", headers=th, data=tok_payload, timeout=to, proxies=prox, verify=False)
    if r2.status_code != 200:
        return None
    j2 = r2.json()
    if j2.get("code") != 0:
        return None

    return {
        "uid": uid,
        "password": password,
        "access_token": j2["data"]["access_token"],
        "open_id": j2["data"]["open_id"],
        "ua": ua,
        "proxy_url": proxy_url,
        "prox": prox,
    }


def _race_oauth_with_proxies(api_base: str, reg: str, appv: str):
    """Races 1 Direct connection + up to 14 fast proxies simultaneously. First winner takes all!"""
    swarm = _get_proxy_swarm(14)
    candidates = [None] + swarm  # None = Direct connection racing alongside 14 proxies
    win_event = threading.Event()
    winner = {}

    def _racer(p_url):
        if win_event.is_set() or _STOP_GLOBAL.is_set():
            return
        try:
            res = _oauth_step_attempt(api_base, reg, appv, proxy_url=p_url)
            if res and not win_event.is_set():
                win_event.set()
                winner["data"] = res
        except Exception:
            pass

    with concurrent.futures.ThreadPoolExecutor(max_workers=len(candidates)) as ex:
        futs = [ex.submit(_racer, p) for p in candidates]
        for _ in concurrent.futures.as_completed(futs):
            if win_event.is_set():
                break

    res = winner.get("data")
    if res and res.get("proxy_url"):
        _save_elite_proxy(res["proxy_url"])
    return res


# ==================== HYPER-SPEED ACCOUNT PIPELINE ====================
def create_one_fast(region="BD", custom_prefix="MASHUK", custom_bio="", vc=None):
    reg = str(region or "BD").upper()
    lang_reg = LANG_MAP.get(reg, "bn")
    aliases = ALIASES.get(reg, [reg])
    if vc:
        rel_ver, remote_v, major_base, api_base, appv = vc
    else:
        rel_ver, remote_v, major_base, api_base, appv = _check_version(reg)
    client_ver = remote_v or appv
    session = _get_session()

    try:
        # 1 & 2. Race Direct + 14 Fast Proxies simultaneously for instant Guest + Token
        oauth = _race_oauth_with_proxies(api_base, reg, appv)
        if not oauth:
            return None

        uid = oauth["uid"]
        password = oauth["password"]
        access_token = oauth["access_token"]
        open_id = oauth["open_id"]
        ua = oauth["ua"]
        prox = oauth["prox"]
        via_proxy = bool(oauth["proxy_url"])

        name = _make_name(custom_prefix)

        # 3. MajorRegister
        proto = _build_proto({
            1: name, 2: access_token, 3: open_id, 5: 102000007, 6: 4, 7: 1, 13: 1,
            14: _encode_f14(open_id), 15: lang_reg, 16: 1, 22: _FIELD_22,
        })
        enc_reg = _encrypt_aes(proto)
        mh = {
            "User-Agent": ua,
            "Accept-Encoding": "deflate, gzip",
            "X-GA-SV": str(int(time.time())),
            "Authorization": f"Bearer {access_token}",
            "X-GA": "v1 1",
            "ReleaseVersion": str(rel_ver),
            "Content-Type": "application/octet-stream",
            "X-Unity-Version": "2018.4.12f1",
        }
        r = session.post(f"{major_base}/MajorRegister", headers=mh, data=enc_reg, timeout=(3.0, 6.0), verify=False)
        if r.status_code != 200:
            return None

        # 4. MajorLogin + ChooseRegion
        enc_login, _ = _build_major_login(open_id, access_token, region=reg, client_ver=client_ver)
        r = session.post(f"{major_base}/MajorLogin", headers=mh, data=enc_login, timeout=(3.0, 6.0), verify=False)
        if r.status_code != 200:
            return None

        parsed = _extract_major_login(r.content)
        if parsed and parsed.get("jwt"):
            token = parsed["jwt"]
            surl = parsed.get("url")
            acc_id = parsed.get("account_id")
        else:
            m = re.search(rb"eyJ[A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]+", r.content)
            if not m:
                return None
            token = m.group(0).decode("utf-8", errors="ignore")
            surl = None
            acc_id = None

        if not surl:
            chosen = None
            ch_hdr = dict(mh)
            ch_hdr["Authorization"] = f"Bearer {token}"
            for reg_try in aliases:
                cr_enc = _encrypt_aes(_build_proto({1: reg_try}))
                cr = session.post(f"{major_base}/ChooseRegion", headers=ch_hdr, data=cr_enc, timeout=(3.0, 6.0), verify=False)
                if cr.status_code == 200:
                    chosen = reg_try
                    break
            if not chosen:
                return None
            r2 = session.post(f"{major_base}/MajorLogin", headers=mh, data=enc_login, timeout=(3.0, 6.0), verify=False)
            p2 = _extract_major_login(r2.content) if r2.status_code == 200 else None
            if p2 and p2.get("url"):
                token = p2.get("jwt") or token
                surl = p2["url"]
                acc_id = p2.get("account_id") or acc_id
            else:
                return None

        if not surl.startswith(("http://", "https://")):
            surl = "https://" + surl
        surl = surl.rstrip("/")

        # 5. Parallel Activation + Auto Bio Set
        final_bio = custom_bio.strip() if custom_bio.strip() else random.choice(DEFAULT_BIO_LIST)
        with concurrent.futures.ThreadPoolExecutor(max_workers=3) as p_ex:
            f_node = p_ex.submit(_activate_via_node_fast, str(uid), password, reg)
            f_gld = p_ex.submit(_direct_get_login_data, surl, mh, token, enc_login, None)
            f_bio = p_ex.submit(_apply_auto_bio, token, surl, rel_ver, final_bio, None)

            gld_raw = f_gld.result()
            gw_info = f_node.result()
            bio_added = f_bio.result()

        activated = bool(gld_raw) or bool(gw_info.get("ok"))
        if not activated:
            return None

        if gld_raw:
            for off in (0, 64, 48, 32, 80, 16, 128, 8):
                if off >= len(gld_raw):
                    continue
                c = _decode_pb(gld_raw[off:])
                if c and len(c) >= 3:
                    acc_id = acc_id or c.get(1) or c.get(5)
                    break

        if not acc_id:
            acc_id = gw_info.get("account_id") or uid

        return {
            "status": "GEN+ACTIVE",
            "nickname": name,
            "game_uid": str(acc_id),
            "login_uid": str(uid),
            "password": password,
            "bio": final_bio,
            "bio_added": bio_added,
            "via_proxy": via_proxy,
            "server": reg,
            "activated": True,
            "jwt_token": token,
            "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }
    except Exception:
        return None


# ==================== SAVE HELPERS ====================
def _is_rare_account(acc: dict) -> bool:
    gid = str(acc.get("game_uid", ""))
    luid = str(acc.get("login_uid", ""))
    nick = str(acc.get("nickname", ""))
    for id_val in (gid, luid):
        if re.search(r"(\d)\1\1", id_val):
            return True
        if any(seq in id_val for seq in ("1234", "2345", "3456", "4567", "5678", "6789", "0000", "777", "999")):
            return True
    if any(g in nick for g in ("么", "ツ", "乂", "乡", "★", "✦")):
        return True
    return False


def _append_json_file(filepath: str, entry: dict):
    data = []
    if os.path.exists(filepath):
        try:
            with open(filepath, "r", encoding="utf-8") as f:
                data = json.load(f)
            if not isinstance(data, list):
                data = []
        except Exception:
            data = []
    data.append(entry)
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def save_account(acc: dict, region: str):
    out_dir = _ensure_output_dir()
    reg_low = str(region or "bd").strip().lower()

    gen_active_txt = os.path.join(out_dir, f"gen_active_{reg_low}.txt")
    gen_active_json = os.path.join(out_dir, f"gen_active_{reg_low}.json")
    uid_pass_txt = os.path.join(out_dir, "account_uid_pass.txt")
    rare_json = os.path.join(out_dir, "account_rare.json")

    with _SAVE_LOCK:
        _append_json_file(gen_active_json, acc)

        with open(gen_active_txt, "a", encoding="utf-8") as f:
            f.write(
                f"[{acc['status']}] Name: {acc['nickname']} | GameUID: {acc['game_uid']} | "
                f"UID: {acc['login_uid']} | Pass: {acc['password']} | "
                f"Bio: {acc['bio']} | Server: {acc['server']}\n"
            )

        with open(uid_pass_txt, "a", encoding="utf-8") as f:
            f.write(f"{acc['login_uid']}:{acc['password']}\n")

        if _is_rare_account(acc):
            _append_json_file(rare_json, acc)


# ==================== MAIN RUNNER ====================
def main():
    print_banner()
    _ensure_output_dir()
    _warmup_node()
    _start_proxy_harvester()

    reg_in = _ask_styled("STEP 01", "Select Server Region", "(BD / IND) [Default: BD]", "BD").upper()
    region = "IND" if reg_in == "IND" else "BD"
    reg_low = region.lower()
    print()

    name_in = _ask_styled("STEP 02", "Account Name Prefix", "[Default: MASHUK]", "MASHUK")
    custom_name = name_in if name_in.strip() else "MASHUK"
    print()

    bio_in = _ask_styled("STEP 03", "Auto Account Bio", "(Enter = Auto MASHUK Bio)", "")
    custom_bio = bio_in.strip()
    print()

    cnt_in = _ask_styled("STEP 04", "Koi Ta Account? (Count)", "(0 = Infinity) [Default: 1]", "1")
    count = int(cnt_in) if cnt_in.isdigit() else 1
    infinity_mode = (count == 0)

    t_start = time.monotonic()
    vc = _check_version(region)
    pool_sz = len(_FAST_PROXIES) + len(_ELITE_PROXIES)

    bio_preview = re.sub(r"\[[^\]]*\]", "", custom_bio).strip() if custom_bio else "Auto Stylish MASHUK Bio"
    ready_box = _draw_box(
        title="HYPER MULTI-PROXY ENGINE",
        rows=[
            f"{C.BGRN}✔ Swarm Pool:{C.R} {C.BWHT}{pool_sz}+ Live Proxies + Direct Race{C.R}",
            f"{C.CYN}▸ Name:{C.R} {C.BYEL}{custom_name}{C.R}  {C.D}│{C.R}  {C.CYN}Region:{C.R} {C.BYEL}{region}{C.R}  {C.D}│{C.R}  {C.CYN}Target:{C.R} {C.BWHT}{'∞' if infinity_mode else count}{C.R}",
            f"{C.MAG}▸ Auto Bio:{C.R} {C.WHT}{bio_preview}{C.R}",
        ],
        border_color=C.BGRN,
        badge="MASHUK",
    )
    print(f"\n{ready_box}", flush=True)

    created = 0
    done_lock = threading.Lock()
    target_stop = threading.Event()

    def _worker():
        nonlocal created
        while not _STOP_GLOBAL.is_set() and not target_stop.is_set():
            t0 = time.monotonic()
            res = create_one_fast(region=region, custom_prefix=custom_name, custom_bio=custom_bio, vc=vc)
            if isinstance(res, dict):
                with done_lock:
                    if not infinity_mode and created >= count:
                        target_stop.set()
                        return
                    created += 1
                    cur_idx = created
                    if not infinity_mode and created >= count:
                        target_stop.set()
                save_account(res, region)
                dt = time.monotonic() - t0
                is_rare = _is_rare_account(res)
                print_account_card(cur_idx, "∞" if infinity_mode else count, res, dt, is_rare)
            else:
                time.sleep(0.05)

    workers = 16 if infinity_mode else min(16, count)
    try:
        with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as ex:
            futs = [ex.submit(_worker) for _ in range(workers)]
            for f in concurrent.futures.as_completed(futs):
                try:
                    f.result()
                except Exception:
                    pass
    except KeyboardInterrupt:
        _STOP_GLOBAL.set()
        target_stop.set()
        with _PRINT_LOCK:
            print(f"\n  {C.BYEL}[!] Stopped by user.{C.R}")

    total_sec = time.monotonic() - t_start
    target_lbl = "∞" if infinity_mode else str(count)
    summary_box = _draw_box(
        title="GEN+ACTIVE COMPLETE",
        rows=[
            f"{C.BGRN}✔ Saved (GEN+ACTIVE):{C.R} {C.BWHT}{created}/{target_lbl} ID(s){C.R}  {C.D}│{C.R}  {C.CYN}Time:{C.R} {C.BYEL}{total_sec:.2f}s{C.R}",
            "---",
            f"{C.YEL}Saved Folder:{C.R} {C.BWHT}{OUTPUT_FOLDER}/{C.R}",
            f"  {C.MINT}•{C.R} {C.WHT}gen_active_{reg_low}.txt{C.R}  {C.D}&{C.R}  {C.WHT}gen_active_{reg_low}.json{C.R}",
            f"  {C.MINT}•{C.R} {C.WHT}account_uid_pass.txt{C.R} {C.D}(Full unmasked uid:pass){C.R}",
            f"  {C.MINT}•{C.R} {C.WHT}account_rare.json{C.R}",
        ],
        border_color=C.BGRN,
        badge="DONE",
    )
    print(f"\n{summary_box}\n", flush=True)


if __name__ == "__main__":
    main()
