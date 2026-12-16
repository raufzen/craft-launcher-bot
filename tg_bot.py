#!/usr/bin/env python3
"""FF Craftland Launcher Bot.

Flow per request:
  1. quota check  (free runs/day, then credits)
  2. fresh guest account generated for THAT user (not saved)
  3. launcher logs in, sends MATCH-START, joins the room
  4. result reported (joined / reason)

Env: TELEGRAM_TOKEN, ADMIN_IDS, FREE_DAILY, MAX_SECONDS, DAILY_GEN_CAP
CREATE BY RAUFZEN · t.me/buildwithrauf
"""

import asyncio
import datetime
import html
import json
import os
import re
import sys
import threading
import time

import aiohttp

import store

BASE = os.path.dirname(os.path.abspath(__file__))
LAUNCHER = os.path.join(BASE, "launcher")
RUNNER = os.path.join(LAUNCHER, "run_match.py")
GEN_DIR = os.path.join(BASE, "gen")
GEN_CLI = os.path.join(GEN_DIR, "gen_cli.py")

CONFIG_PATH = os.path.join(BASE, "config.json")
USERS_PATH = os.path.join(BASE, "users.json")
STATE_PATH = os.path.join(BASE, "state.json")
POOL_PATH = os.path.join(BASE, "pool_accounts.json")

ANSI = re.compile(r"\x1b\[[0-9;]*m")
CODE_RE = re.compile(r"^#?FREEFIRE[A-Za-z0-9]+$|^[A-Za-z0-9_\-]{4,64}$", re.I)

DEFAULTS = {
    "token": "",
    "admin_ids": [],
    "default_seconds": 90,
    "max_seconds": 900,
    "free_daily": 3,
    "daily_gen_cap": 60,
    "branding": "CREATE BY RAUFZEN",
    "contact": "https://t.me/buildwithrauf",
}

LINE = "━━━━━━━━━━━━━━━━━━━━"

FF_VER_URL = (
    "https://version.ggwhitehawk.com/live/ver.php?version=1.134.21&lang=hi"
    "&device=android&channel=android&appstore=googleplay&region=IND"
    "&whitelist_version=1.3.0&whitelist_sp_version=1.0.0"
)



def log(msg):
    print("[%s] %s" % (time.strftime("%H:%M:%S"), msg), flush=True)


def load_json(path, default):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def save_json(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    os.replace(tmp, path)


CFG = {**DEFAULTS, **load_json(CONFIG_PATH, {})}
CFG["token"] = os.environ.get("TELEGRAM_TOKEN", "").strip() or CFG.get("token", "")
for _k in ("free_daily", "max_seconds", "daily_gen_cap", "default_seconds"):
    if os.environ.get(_k.upper()):
        try:
            CFG[_k] = int(os.environ[_k.upper()])
        except ValueError:
            pass
if os.environ.get("ADMIN_IDS") is not None:
    CFG["admin_ids"] = [int(x) for x in re.findall(r"\d+", os.environ["ADMIN_IDS"])]

USERS = load_json(USERS_PATH, {})
STATE = load_json(STATE_PATH, {"gen_day": "", "gen_count": 0, "pool_index": 0,
                               "default_seconds": CFG["default_seconds"]})

DIRTY = {"state": False, "pool": False}


def _pull_remote_state():
    """Restore credits / used-account index after a deploy (Render has no disk)."""
    if not store.enabled():
        return
    data, _ = store.get("state.json")
    if not isinstance(data, dict):
        return
    rstate = data.get("state") or {}
    rusers = data.get("users") or {}
    if rstate:
        STATE.update(rstate)
    if rusers:
        USERS.clear()
        USERS.update(rusers)
    log("remote state loaded: pool_index=%s users=%s" % (
        STATE.get("pool_index"), len(USERS)))


def _merge_accounts(current, incoming):
    known = {str(a.get("uid")) for a in current}
    added = 0
    for acc in incoming or []:
        if not isinstance(acc, dict):
            continue
        uid = str(acc.get("uid") or "").strip()
        if not uid or uid in known:
            continue
        acc["uid"] = uid
        acc.setdefault("region", "IND")
        current.append(acc)
        known.add(uid)
        added += 1
    return added


def _load_pool():
    if store.enabled():
        remote, _ = store.get("pool.json")
        if isinstance(remote, list) and remote:
            return remote
    pool = load_json(POOL_PATH, [])
    if pool:
        return pool
    raw = os.environ.get("ACCOUNT_POOL")
    if raw:
        try:
            return json.loads(raw)
        except Exception:
            log("ACCOUNT_POOL env parse failed")
    # chunked env vars: ACCOUNT_POOL_1, ACCOUNT_POOL_2, ...
    chunks = []
    i = 1
    while True:
        chunk = os.environ.get("ACCOUNT_POOL_%d" % i)
        if not chunk:
            break
        chunks.append(chunk)
        i += 1
    if chunks:
        try:
            return json.loads("".join(chunks))
        except Exception:
            log("ACCOUNT_POOL_* env parse failed")
    return []


_pull_remote_state()
POOL = _load_pool()


def _push_state():
    ok = store.put("state.json", {"state": STATE, "users": USERS, "ts": int(time.time())},
                   message="state sync")
    if not ok:
        log("state push failed")
    return ok


def _push_pool():
    ok = store.put("pool.json", POOL, message="pool sync (%d accounts)" % len(POOL))
    if not ok:
        log("pool push failed")
    return ok


def _sync_worker():
    """Debounced writes + periodic pull of freshly added accounts."""
    last_pull = 0
    while True:
        time.sleep(8)
        try:
            if not store.enabled():
                continue
            if DIRTY["state"] and _push_state():
                DIRTY["state"] = False
            if DIRTY["pool"] and _push_pool():
                DIRTY["pool"] = False
            if time.time() - last_pull > 240:
                last_pull = time.time()
                remote, _ = store.get("pool.json")
                if isinstance(remote, list):
                    added = _merge_accounts(POOL, remote)
                    if added:
                        log("pool refresh: +%d (total %d)" % (added, len(POOL)))
        except Exception as e:
            log("sync error: %s" % type(e).__name__)



def pool_left():
    return max(0, len(POOL) - int(STATE.get("pool_index", 0)))


def pool_take():
    idx = int(STATE.get("pool_index", 0))
    if idx >= len(POOL):
        return None
    acc = POOL[idx]
    STATE["pool_index"] = idx + 1
    save_json(STATE_PATH, STATE)
    DIRTY["state"] = True
    return dict(acc)


# ─────────────────────────── quota ────────────────────────────
def _today():
    return datetime.date.today().isoformat()


def user_rec(uid):
    rec = USERS.setdefault(str(uid), {"credits": 0, "free_date": "", "free_used": 0})
    if rec.get("free_date") != _today():
        rec["free_date"] = _today()
        rec["free_used"] = 0
    return rec


def is_admin(uid):
    return uid in (CFG.get("admin_ids") or [])


def quota(uid):
    rec = user_rec(uid)
    free_left = max(0, int(CFG["free_daily"]) - int(rec.get("free_used", 0)))
    return free_left, int(rec.get("credits", 0))


def spend(uid):
    """Returns 'admin' / 'free' / 'credit' / None (nothing left)."""
    if is_admin(uid):
        return "admin"
    rec = user_rec(uid)
    if rec["free_used"] < int(CFG["free_daily"]):
        rec["free_used"] += 1
        save_json(USERS_PATH, USERS)
        DIRTY["state"] = True
        return "free"
    if rec.get("credits", 0) >= 1:
        rec["credits"] -= 1
        save_json(USERS_PATH, USERS)
        DIRTY["state"] = True
        return "credit"
    return None


def refund(uid, kind):
    """Give a run back when the failure is on Garena's side, not the user's."""
    if not kind or kind == "admin":
        return False
    rec = user_rec(uid)
    if kind == "free":
        rec["free_used"] = max(0, int(rec.get("free_used", 0)) - 1)
    else:
        rec["credits"] = int(rec.get("credits", 0)) + 1
    save_json(USERS_PATH, USERS)
    DIRTY["state"] = True
    return True


def gen_budget():
    if STATE.get("gen_day") != _today():
        STATE["gen_day"] = _today()
        STATE["gen_count"] = 0
    return int(STATE["gen_count"]) < int(CFG["daily_gen_cap"])


def gen_used():
    if STATE.get("gen_day") != _today():
        return 0
    return int(STATE.get("gen_count", 0))


async def gen_take():
    STATE["gen_count"] = gen_used() + 1
    STATE["gen_day"] = _today()
    save_json(STATE_PATH, STATE)
    DIRTY["state"] = True


# ─────────────────────────── telegram ────────────────────────────
class Tg:
    def __init__(self, token):
        self.base = "https://api.telegram.org/bot%s/" % token
        self.session = None

    async def start(self):
        self.session = aiohttp.ClientSession(
            timeout=aiohttp.ClientTimeout(total=70))

    async def close(self):
        if self.session:
            await self.session.close()

    async def call(self, method, **params):
        for attempt in range(3):
            try:
                async with self.session.post(self.base + method, json=params) as r:
                    data = await r.json(content_type=None)
                    if data.get("ok"):
                        return data.get("result")
                    code = data.get("error_code")
                    if code == 429:
                        await asyncio.sleep(int((data.get("parameters") or {}).get("retry_after", 3)))
                        continue
                    desc = data.get("description") or ""
                    if code == 400 and "not modified" in desc:
                        return None
                    if code == 400 and params.get("parse_mode"):
                        log("TG-HTML %s: %s" % (method, desc[:120]))
                        params.pop("parse_mode", None)
                        continue
                    log("TG-ERR %s %s" % (method, str(data)[:180]))
                    return None
            except Exception as e:
                log("TG-EXC %s %s" % (method, type(e).__name__))
                await asyncio.sleep(1.5)
        return None

    async def send(self, chat_id, text, **kw):
        return await self.call("sendMessage", chat_id=chat_id, text=text,
                               disable_web_page_preview=True, **kw)

    async def edit(self, chat_id, message_id, text, **kw):
        return await self.call("editMessageText", chat_id=chat_id,
                               message_id=message_id, text=text,
                               disable_web_page_preview=True, **kw)


BOT = None


# ─────────────────────────── launcher / generator ────────────────────────────
JOBS = asyncio.Lock()
CURRENT = {"proc": None, "chat": None, "started": 0}
COOLDOWN = {}


async def _read_lines(proc, on_line, max_lines=400):
    buf = []
    while True:
        raw = await proc.stdout.readline()
        if not raw:
            break
        line = ANSI.sub("", raw.decode("utf-8", "ignore")).rstrip()
        if not line:
            continue
        on_line(line)
        buf.append(line)
        if len(buf) > max_lines:
            buf.pop(0)
    return buf


async def generate_account(region="IND", prefix="RAUFZEN", timeout=300):
    acc = {}

    def on_line(line):
        if line.startswith("GEN "):
            try:
                acc.update(json.loads(line[4:]))
            except Exception:
                pass

    proc = await asyncio.create_subprocess_exec(
        sys.executable, "-u", GEN_CLI, region, prefix,
        cwd=GEN_DIR, stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.STDOUT)
    try:
        await asyncio.wait_for(_read_lines(proc, on_line), timeout=timeout)
        await asyncio.wait_for(proc.wait(), timeout=20)
    except asyncio.TimeoutError:
        try:
            proc.kill()
        except Exception:
            pass
    return acc or None


async def run_launcher(acc, code, seconds):
    info = {}
    reason = [None]

    def on_line(line):
        if "account=" in line and "nick='" in line:
            m = re.search(r"account=(\d+)\s+nick='([^']*)'", line)
            if m:
                info["account"], info["nick"] = m.group(1), m.group(2)
        m = re.search(r"room_code\s*:\s*'([^']*)'", line)
        if m:
            info["room_code"] = m.group(1)
        m = re.search(r"room_name\s*:\s*'([^']*)'", line)
        if m:
            info["room_name"] = m.group(1)
        m = re.search(r"match_id\s*:\s*(\d+)", line)
        if m:
            info["match_id"] = m.group(1)
        if "no UDP server" in line:
            if not (reason[0] and "protection" in reason[0].lower()):
                reason[0] = "Room ne reply nahi diya — code band/invalid hai"
        elif "HELLO echo] not received" in line:
            reason[0] = "UDP HELLO ka jawab nahi aaya — dobara try karein"
        elif "cmd=176 NOT received" in line or "cmd=176 never arrived" in line:
            reason[0] = "Join confirm nahi aaya"
        elif "login failed" in line:
            if "protection" in line.lower():
                reason[0] = "Garena OB56 protection ne login block kar diya — bot update ka intezar karein"
            else:
                reason[0] = "Login fail — account/network"
        elif line.startswith("FATAL"):
            reason[0] = line[6:].strip()[:180]
        elif "PIN " in line and "FAILED" in line:
            reason[0] = "Garena host reachable nahi"
        m = re.search(r"RESULT: joined=(\w+)", line)
        if m:
            info["joined"] = m.group(1) == "True"

    proc = await asyncio.create_subprocess_exec(
        sys.executable, "-u", RUNNER, acc["uid"], acc["password"],
        code or "-", str(seconds),
        cwd=LAUNCHER, stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.STDOUT)
    CURRENT.update(proc=proc, started=time.time())
    try:
        await asyncio.wait_for(_read_lines(proc, on_line), timeout=seconds + 240)
        await asyncio.wait_for(proc.wait(), timeout=20)
    except asyncio.TimeoutError:
        reason[0] = reason[0] or "Timeout"
        try:
            proc.kill()
        except Exception:
            pass
    finally:
        CURRENT["proc"] = None
    return info, reason[0]


# ─────────────────────────── run flow ────────────────────────────
def _login_issue(reason):
    return bool(reason) and ("Login fail" in reason or "reachable" in reason)


def fmt_run(acc, info, reason, seconds, source, refunded=False):
    joined = bool(info.get("joined"))
    head = "✅ <b>JOIN HO GAYA</b>" if joined else "❌ <b>Join nahi hua</b>"
    rows = [
        head,
        LINE,
        "👤 <b>Account</b>   <code>%s</code>" % html.escape(acc["uid"]),
        "🆔 <b>Game UID</b>  <code>%s</code>" % html.escape(acc.get("game_uid") or "-"),
    ]
    if info.get("nick"):
        rows.append("🏷 <b>Nick</b>       %s" % html.escape(info["nick"]))
    rows.append("🌍 <b>Region</b>    %s · level 2" % html.escape(acc.get("region", "IND")))
    if info.get("room_code"):
        rows.append("🎯 <b>Room</b>      <code>%s</code> · %s" % (
            html.escape(info["room_code"]), html.escape(info.get("room_name") or "-")))
    if info.get("match_id"):
        rows.append("🔗 <b>Match</b>     <code>%s</code>" % info["match_id"])
    rows.append("⏱ <b>Session</b>   %ss" % int(seconds))
    rows.append("🎟 <b>Quota</b>     %s" % source)
    if refunded:
        rows.append("↩️ Quota refund ho gaya (Garena issue)")
    if not joined and reason:
        rows += [LINE, "⚠️ %s" % html.escape(reason)]
    rows += [LINE, "<i>%s · %s</i>" % (CFG["branding"], CFG["contact"])]
    return "\n".join(rows)


async def handle_run(chat, uid, code, seconds):
    async with JOBS:
        kind = spend(uid)
        if not kind:
            await BOT.send(chat, (
                "🚫 <b>Quota khatam</b>\n%s\n"
                "Aaj ke free runs: <b>0</b> · Credits: <b>0</b>\n\n"
                "Credits ke liye admin se raabta karein:\n%s"
            ) % (LINE, CFG["contact"]), parse_mode="HTML")
            return

        if not gen_budget():
            await BOT.send(chat, "🚫 Aaj ka global limit (%d accounts) poora ho gaya. Kal try karein."
                           % int(CFG["daily_gen_cap"]))
            return

        msg = await BOT.send(chat, (
            "🎮 <b>Run shuru</b>\n%s\n"
            "🎯 Code: <code>%s</code>\n"
            "⏱ Session: %ss\n\n"
            "① Fresh account ban raha hai…"
        ) % (LINE, html.escape(code), int(seconds)), parse_mode="HTML")
        log("RUN chat=%s user=%s code=%s secs=%s quota=%s" % (chat, uid, code, seconds, kind))

        acc, info, reason = None, {}, None
        for attempt in (1, 2):
            acc = pool_take()
            source = "pool"
            if not acc:
                acc = await generate_account("IND", "RX")
                source = "gen"
            if not acc:
                log("NO ACCOUNT attempt=%d (pool_empty, gen_failed)" % attempt)
                if attempt == 1:
                    continue
                break
            if source == "gen":
                await gen_take()
            log("ACC source=%s uid=%s game=%s pool_left=%d" % (
                source, acc.get("uid"), acc.get("game_uid"), pool_left()))
            # give Garena a moment to release the session the generator used
            await asyncio.sleep(4 if attempt == 1 else 1)

            if msg:
                await BOT.edit(chat, msg["message_id"], (
                    "🎮 <b>Run shuru</b>\n%s\n"
                    "🎯 Code: <code>%s</code>\n"
                    "⏱ Session: %ss\n\n"
                    "① ✅ Account ban gaya <code>%s</code>\n"
                    "② Match join ho raha hai…%s"
                ) % (LINE, html.escape(code), int(seconds), html.escape(acc["uid"]),
                     "" if attempt == 1 else "\n🔁 Dusra account try ho raha hai"),
                    parse_mode="HTML")

            info, reason = await run_launcher(acc, code, seconds)
            if info.get("joined") or attempt == 2 or not _login_issue(reason):
                break
            log("RETRY with a new account after login issue")

        if not acc:
            refund(uid, kind)
            await BOT.send(chat, (
                "⚠️ <b>Account available nahi</b>\n%s\n"
                "Pool khatam hai aur naya account bhi nahi bana.\n"
                "Aapka quota wapas kar diya gaya hai.\n"
                "Admin se refill karwayein: %s"
            ) % (LINE, CFG["contact"]), parse_mode="HTML")
            return

        refunded = bool(reason and "protection" in reason.lower() and refund(uid, kind))
        text = fmt_run(acc, info, reason, seconds,
                       "admin (free)" if kind == "admin" else
                       ("free run" if kind == "free" else "1 credit"),
                       refunded=refunded)
        if msg:
            await BOT.edit(chat, msg["message_id"], text, parse_mode="HTML")
        else:
            await BOT.send(chat, text, parse_mode="HTML")
        log("DONE chat=%s joined=%s" % (chat, bool(info.get("joined"))))


# ─────────────────────────── UI text ────────────────────────────
def help_text(uid):
    free_left, credits = quota(uid)
    if is_admin(uid):
        quota_line = "♾ <b>Unlimited</b> (admin)"
    else:
        quota_line = "🎁 Free aaj: <b>%d</b>   💎 Credits: <b>%d</b>" % (free_left, credits)
    return (
        "🎮 <b>FF CRAFTLAND LAUNCHER</b>\n"
        "%s\n"
        "<i>Bas map code bhejein — account, login, join sab bot karega.</i>\n\n"
        "📊 <b>Aapka quota</b>\n%s\n\n"
        "⚡ <b>Kaise use karein</b>\n"
        "1️⃣ Map/room code copy karein\n"
        "2️⃣ Yahan bhej dein\n"
        "3️⃣ Bot naya account bana kar join karega\n\n"
        "🧾 <b>Commands</b>\n"
        "┣ /run CODE 300 — custom session\n"
        "┣ /credits — quota dekhein\n"
        "┣ /time 120 — default session\n"
        "┣ /stop — run band\n"
        "┗ /help — ye menu\n\n"
        "🔑 <b>Code format</b>\n"
        "<code>Q07D64</code> · 36-char craftland ID · <code>FREEFIRE123</code>\n\n"
        "%s\n"
        "<i>%s · %s</i>"
    ) % (LINE, quota_line, LINE, CFG["branding"], CFG["contact"])


def allowed(user_id):
    admins = CFG.get("admin_ids") or []
    return (not admins) or (user_id in admins)


# ─────────────────────────── handlers ────────────────────────────
async def handle(update):
    msg = update.get("message") or {}
    text = (msg.get("text") or "").strip()
    chat = (msg.get("chat") or {}).get("id")
    uid = (msg.get("from") or {}).get("id")
    if not text or not chat or not uid:
        return
    if not allowed(uid):
        await BOT.send(chat, "⛔ Ye bot private hai. Admin se raabta karein:\n%s" % CFG["contact"])
        return

    low = text.lower()

    if low.startswith("/start") or low.startswith("/help") or low.startswith("/menu"):
        await BOT.send(chat, help_text(uid), parse_mode="HTML")
        return

    if low.startswith("/credits") or low.startswith("/balance"):
        free_left, credits = quota(uid)
        await BOT.send(chat, (
            "📊 <b>Aapka quota</b>\n%s\n"
            "🎁 Free runs (aaj): <b>%d</b>/%d\n"
            "💎 Credits: <b>%d</b>\n"
            "📦 Bot pool: <b>%d</b> accounts\n"
            "%s\n<i>1 run = 1 credit (free ke baad)</i>"
        ) % (LINE, free_left, int(CFG["free_daily"]), credits, pool_left(), LINE),
            parse_mode="HTML")
        return

    if low.startswith("/credit"):
        parts = text.split()
        if not is_admin(uid):
            await BOT.send(chat, "⛔ Sirf admin.")
            return
        if len(parts) < 3 or not parts[1].lstrip("-").isdigit() or not parts[2].lstrip("-").isdigit():
            await BOT.send(chat, "Use: <code>/credit 123456789 5</code>", parse_mode="HTML")
            return
        target, amount = parts[1], int(parts[2])
        rec = user_rec(target)
        rec["credits"] = max(0, int(rec.get("credits", 0)) + amount)
        save_json(USERS_PATH, USERS)
        DIRTY["state"] = True
        await BOT.send(chat, "✅ <code>%s</code> ko <b>%d</b> credits. Balance: <b>%d</b>" % (
            target, amount, rec["credits"]), parse_mode="HTML")
        return

    if low.startswith("/addacc"):
        if not is_admin(uid):
            await BOT.send(chat, "⛔ Sirf admin.")
            return
        raw = text[len("/addacc"):].strip()
        lines = [x.strip() for x in re.split(r"[\n;]+", raw) if x.strip()]
        known = {str(a.get("uid")) for a in POOL}
        added = skipped = 0
        for line in lines:
            parts = re.split(r"[\s,:|]+", line)
            if len(parts) < 2 or not parts[0].isdigit():
                skipped += 1
                continue
            acc_uid, pw = parts[0], parts[1]
            if acc_uid in known or len(pw) < 6:
                skipped += 1
                continue
            POOL.append({"uid": acc_uid, "password": pw, "region": "IND"})
            known.add(acc_uid)
            added += 1
        if added:
            save_json(POOL_PATH, POOL)
            DIRTY["pool"] = True
            await BOT.send(chat, (
                "✅ <b>%d</b> account pool me add ho gaye.\n"
                "📦 Pool: <b>%d</b> total · <b>%d</b> baqi"
            ) % (added, len(POOL), pool_left()), parse_mode="HTML")
        else:
            await BOT.send(chat, (
                "❓ Koi valid account nahi mila (skip: %d).\n"
                "Format (har line): <code>UID PASSWORD</code>"
            ) % skipped, parse_mode="HTML")
        return

    if low.startswith("/add"):
        await BOT.send(chat, "ℹ️ Har run par fresh (naya) account use hota hai. Admin <code>/addacc UID PASS</code> se pool bhar sakta hai.",
                       parse_mode="HTML")
        return

    if low.startswith("/del") or low.startswith("/accounts"):
        await BOT.send(chat, "ℹ️ Koi saved account nahi hai. Har user ko fresh account milta hai.",
                       parse_mode="HTML")
        return

    if low.startswith("/time"):
        parts = text.split()
        if len(parts) < 2 or not parts[1].isdigit():
            await BOT.send(chat, "Use: <code>/time 120</code>", parse_mode="HTML")
            return
        secs = max(10, min(int(parts[1]), int(CFG["max_seconds"])))
        STATE["default_seconds"] = secs
        save_json(STATE_PATH, STATE)
        DIRTY["state"] = True
        await BOT.send(chat, "⏱ Default session: <b>%ss</b>" % secs, parse_mode="HTML")
        return

    if low.startswith("/stop"):
        proc = CURRENT.get("proc")
        if proc and proc.returncode is None:
            proc.kill()
            await BOT.send(chat, "⛔ Run band kar diya.")
        else:
            await BOT.send(chat, "Koi run chal nahi raha.")
        return

    if low.startswith("/stats"):
        if not is_admin(uid):
            await BOT.send(chat, "⛔ Sirf admin.")
            return
        await BOT.send(chat, (
            "📈 <b>Stats</b>\n%s\n"
            "👥 Users: <b>%d</b>\n"
            "📦 Pool baqi: <b>%d</b>/%d\n"
            "🏭 Generate aaj: <b>%d</b>/%d\n"
            "⚙️ Default session: <b>%ss</b>"
        ) % (LINE, len(USERS), pool_left(), len(POOL), gen_used(),
             int(CFG["daily_gen_cap"]),
             STATE.get("default_seconds", CFG["default_seconds"])), parse_mode="HTML")
        return

    if low.startswith("/ffver"):
        if not is_admin(uid):
            await BOT.send(chat, "⛔ Sirf admin.")
            return
        try:
            d = await ff_version_info()
            await BOT.send(chat, (
                "🧩 <b>Free Fire version</b>\n%s\n"
                "Release: <b>%s</b>\n"
                "Client: <code>%s</code>\n"
                "Login: <code>%s</code>\n"
                "Aakhri check: <b>%s</b>"
            ) % (LINE, d.get("latest_release_version") or "-",
                 d.get("remote_version") or "-",
                 d.get("server_url") or "-",
                 STATE.get("ff_release") or "abhi set nahi"), parse_mode="HTML")
        except Exception as e:
            await BOT.send(chat, "❌ Version check fail: %s" % type(e).__name__)
        return

    # ── map code / /run ──
    parts = text.split()
    if low.startswith("/run"):
        parts = parts[1:]
        if not parts:
            await BOT.send(chat, "Use: <code>/run Q07D64 90</code>", parse_mode="HTML")
            return
    code = parts[0].lstrip("#")
    if not CODE_RE.match(code):
        await BOT.send(chat, "❓ Code samajh nahi aaya. Example: <code>Q07D64</code>",
                       parse_mode="HTML")
        return

    seconds = STATE.get("default_seconds", CFG["default_seconds"])
    if len(parts) > 1 and parts[1].isdigit():
        seconds = max(20, min(int(parts[1]), int(CFG["max_seconds"])))

    now = time.time()
    if now - COOLDOWN.get(uid, 0) < 15 and not is_admin(uid):
        await BOT.send(chat, "⏳ Thoda intezar karein (15s).")
        return
    COOLDOWN[uid] = now

    if JOBS.locked():
        await BOT.send(chat, "⏳ Ek run pehle se chal raha hai. Thodi der me try karein.")
        return

    asyncio.create_task(handle_run(chat, uid, code, seconds))


# ─────────────────────────── FF version watch ────────────────────────────
async def ff_version_info():
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=12)) as s:
        async with s.get(FF_VER_URL, ssl=False) as r:
            return await r.json(content_type=None)


async def version_watch():
    while True:
        try:
            d = await ff_version_info()
            rel = str(d.get("latest_release_version") or "").strip()
            cv = str(d.get("remote_version") or "").strip()
            old = str(STATE.get("ff_release") or "").strip()
            if rel and rel != old:
                if old:
                    msg = (
                        "🚨 <b>Free Fire update detected</b>\n%s\n"
                        "Release: <b>%s</b>  (pehle <b>%s</b>)\n"
                        "Client: <code>%s</code>\n\n"
                        "Bot/protocol version update karna hoga."
                    ) % (LINE, rel, old, cv or "-")
                    for admin in CFG.get("admin_ids") or []:
                        try:
                            await BOT.send(admin, msg, parse_mode="HTML")
                        except Exception as e:
                            log("verwatch notify %s: %s" % (admin, type(e).__name__))
                STATE["ff_release"] = rel
                STATE["ff_client"] = cv
                save_json(STATE_PATH, STATE)
                DIRTY["state"] = True
                log("FF release %s -> %s (client %s)" % (old or "?", rel, cv))
        except Exception as e:
            log("verwatch error: %s" % type(e).__name__)
        await asyncio.sleep(600)


# ─────────────────────────── health + polling ────────────────────────────
async def health_server(port):
    from aiohttp import web

    async def health(_req):
        return web.json_response({
            "ok": True,
            "users": len(USERS),
            "pool_left": pool_left(),
            "pool_total": len(POOL),
            "gen_today": gen_used(),
            "running": bool(CURRENT.get("proc")),
            "store": store.enabled(),
            "ff_release": STATE.get("ff_release") or "",
            "ff_client": STATE.get("ff_client") or "",
        })

    app = web.Application()
    app.router.add_get("/", health)
    app.router.add_get("/health", health)
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "0.0.0.0", port).start()
    log("health server on :%s" % port)


async def poll():
    offset = 0
    while True:
        try:
            data = await BOT.call("getUpdates", offset=offset, timeout=25,
                                  allowed_updates=["message"])
            for upd in data or []:
                offset = upd["update_id"] + 1
                try:
                    await handle(upd)
                except Exception as e:
                    log("HANDLE-ERR %s: %s" % (type(e).__name__, e))
        except Exception as e:
            log("POLL-ERR %s: %s" % (type(e).__name__, e))
            await asyncio.sleep(2)


async def main():
    global BOT
    if not CFG["token"]:
        print("Token missing (TELEGRAM_TOKEN env or config.json).")
        return 1
    BOT = Tg(CFG["token"])
    await BOT.start()
    if store.enabled():
        threading.Thread(target=_sync_worker, daemon=True).start()
        log("data store: %s (%s)" % (store.REPO, "on" if store.enabled() else "off"))
    asyncio.create_task(version_watch())
    me = await BOT.call("getMe")
    log("bot online: @%s" % ((me or {}).get("username")))
    log("admins: %s | free/day: %s | gen cap: %s | pool: %d/%d" % (
        CFG.get("admin_ids") or "everyone", CFG["free_daily"], CFG["daily_gen_cap"],
        pool_left(), len(POOL)))
    port = os.environ.get("PORT")
    if port:
        try:
            await health_server(int(port))
        except Exception as e:
            log("health error: %s" % e)
    try:
        await poll()
    finally:
        await BOT.close()
    return 0


if __name__ == "__main__":
    try:
        sys.exit(asyncio.run(main()))
    except KeyboardInterrupt:
        print("\nbye")
