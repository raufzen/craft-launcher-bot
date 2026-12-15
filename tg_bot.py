#!/usr/bin/env python3
"""Telegram bot for the FF Craftland launcher.

User sends only a map code; the bot logs in with a saved account, builds the
MATCH-START packet, joins the room and reports what happened.

Run:  python3 tg_bot.py
Deps: aiohttp (already used by the other bots)

CREATE BY RAUFZEN · t.me/buildwithrauf
"""

import asyncio
import html
import json
import os
import re
import sys
import time

import aiohttp

BASE = os.path.dirname(os.path.abspath(__file__))
LAUNCHER = os.path.join(BASE, "launcher")
RUNNER = os.path.join(LAUNCHER, "run_match.py")
CONFIG_PATH = os.path.join(BASE, "config.json")
ACCOUNTS_PATH = os.path.join(BASE, "accounts.json")
STATE_PATH = os.path.join(BASE, "state.json")

ANSI = re.compile(r"\x1b\[[0-9;]*m")
CODE_RE = re.compile(r"^(?:#?FREEFIRE)?[A-Za-z0-9_\-]{4,64}$", re.I)

DEFAULTS = {
    "token": "",
    "admin_ids": [],
    "default_seconds": 60,
    "max_seconds": 900,
    "branding": "CREATE BY RAUFZEN",
    "contact": "https://t.me/buildwithrauf",
}


# ─────────────────────────── storage ────────────────────────────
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
if os.environ.get("ADMIN_IDS") is not None:
    CFG["admin_ids"] = [int(x) for x in re.findall(r"\d+", os.environ["ADMIN_IDS"])]
ACCOUNTS = load_json(ACCOUNTS_PATH, [])
ACCOUNTS_SEEDED = False
if not ACCOUNTS and os.environ.get("SEED_ACCOUNTS"):
    try:
        ACCOUNTS = json.loads(os.environ["SEED_ACCOUNTS"])
        ACCOUNTS_SEEDED = bool(ACCOUNTS)
    except Exception:
        ACCOUNTS = []
STATE = load_json(STATE_PATH, {"default_seconds": CFG["default_seconds"],
                               "last_account": -1})


def mask(pw):
    if len(pw) <= 6:
        return "***"
    return pw[:4] + "*" * 6 + pw[-3:]


def pick_account(index=None):
    if not ACCOUNTS:
        return None
    if index is not None:
        if 1 <= index <= len(ACCOUNTS):
            return ACCOUNTS[index - 1]
        return None
    STATE["last_account"] = (int(STATE.get("last_account", -1)) + 1) % len(ACCOUNTS)
    save_json(STATE_PATH, STATE)
    return ACCOUNTS[STATE["last_account"]]


# ─────────────────────────── telegram ────────────────────────────
class Tg:
    def __init__(self, token):
        self.base = "https://api.telegram.org/bot%s/" % token
        self.session = None

    async def start(self):
        self.session = aiohttp.ClientSession(
            timeout=aiohttp.ClientTimeout(total=60))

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
                    if data.get("error_code") == 429:
                        await asyncio.sleep(int((data.get("parameters") or {}).get("retry_after", 3)))
                        continue
                    if data.get("error_code") == 400 and params.get("parse_mode"):
                        params.pop("parse_mode", None)
                        continue
                    log("TG-ERR %s %s" % (method, str(data)[:200]))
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


def log(msg):
    print("[%s] %s" % (time.strftime("%H:%M:%S"), msg), flush=True)


# ─────────────────────────── launcher run ────────────────────────
JOBS = asyncio.Lock()
CURRENT = {"proc": None, "chat": None, "started": 0}


async def run_launcher(chat_id, code, seconds, account):
    async with JOBS:
        msg = await BOT.send(chat_id, (
            "⏳ <b>Run start</b>\n"
            "▸ Code: <code>%s</code>\n"
            "▸ Account: <code>%s</code>\n"
            "▸ Session: %ss\n\n"
            "<i>Login → MATCH-START → UDP join…</i>"
        ) % (html.escape(code), html.escape(account["uid"]), int(seconds)),
            parse_mode="HTML")

        log("RUN chat=%s code=%s acc=%s secs=%s" % (chat_id, code, account["uid"], seconds))

        proc = await asyncio.create_subprocess_exec(
            sys.executable, "-u", RUNNER,
            account["uid"], account["password"], code or "-", str(seconds),
            cwd=LAUNCHER,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
        )
        CURRENT.update(proc=proc, chat=chat_id, started=time.time())

        lines = []
        info = {}
        reason = None

        async def pump():
            nonlocal reason
            while True:
                raw = await proc.stdout.readline()
                if not raw:
                    break
                line = ANSI.sub("", raw.decode("utf-8", "ignore")).rstrip()
                if not line:
                    continue
                lines.append(line)
                if len(lines) > 400:
                    lines.pop(0)

                if "account=" in line and "nick=" in line:
                    m = re.search(r"account=(\d+)\s+nick='([^']*)'", line)
                    if m:
                        info["account"] = m.group(1)
                        info["nick"] = m.group(2)
                m = re.search(r"room_code\s*:\s*'([^']*)'", line)
                if m:
                    info["room_code"] = m.group(1)
                m = re.search(r"room_name\s*:\s*'([^']*)'", line)
                if m:
                    info["room_name"] = m.group(1)
                m = re.search(r"match_id\s*:\s*(\d+)", line)
                if m:
                    info["match_id"] = m.group(1)
                if "UDP server received" in line:
                    info["udp"] = True
                if "no UDP server" in line:
                    reason = "Room/server ne reply nahi kiya (code band ya invalid?)"
                if "HELLO echo] not received" in line:
                    reason = "UDP HELLO ka jawab nahi aaya (server busy/protocol mismatch)"
                if "cmd=176 NOT received" in line or "cmd=176 never arrived" in line:
                    reason = "Join confirm (cmd=176) nahi aaya"
                if line.startswith("FATAL"):
                    reason = line[6:].strip()[:200]
                if line.startswith("PIN ") and "FAILED" in line:
                    reason = "Garena OAuth host reachable nahi (network issue)"
                m = re.search(r"RESULT: joined=(\w+)", line)
                if m:
                    info["joined"] = (m.group(1) == "True")
                if "login failed" in line:
                    reason = "Login fail (uid/password ya network)"
                if "OAuth" in line and "HTTP" in line:
                    reason = line[:200]

        try:
            await asyncio.wait_for(pump(), timeout=seconds + 180)
            await asyncio.wait_for(proc.wait(), timeout=30)
        except asyncio.TimeoutError:
            reason = "Timeout — launcher ne jawab nahi diya"
            try:
                proc.kill()
            except Exception:
                pass
        except asyncio.CancelledError:
            try:
                proc.kill()
            except Exception:
                pass
            raise
        finally:
            CURRENT.update(proc=None, chat=None)

        joined = bool(info.get("joined"))
        head = "✅ <b>JOINED</b>" if joined else "❌ <b>Join nahi hua</b>"
        rows = [head, ""]
        if info.get("nick"):
            rows.append("▸ Account: <b>%s</b> (<code>%s</code>)" % (
                html.escape(info["nick"]), html.escape(info["account"])))
        if info.get("room_code"):
            rows.append("▸ Room: <code>%s</code> · %s" % (
                html.escape(info["room_code"]), html.escape(info.get("room_name") or "-")))
        if info.get("match_id"):
            rows.append("▸ Match ID: <code>%s</code>" % info["match_id"])
        rows.append("▸ Session: %ss" % int(seconds))
        if not joined and reason:
            rows.append("\n⚠️ %s" % html.escape(reason))
        if joined:
            rows.append("\n<i>Account room me hai.</i>")
        rows.append("\n<i>%s · %s</i>" % (CFG["branding"], CFG["contact"]))

        text = "\n".join(rows)
        if msg:
            await BOT.edit(chat_id, msg["message_id"], text, parse_mode="HTML")
        else:
            await BOT.send(chat_id, text, parse_mode="HTML")

        log("DONE chat=%s joined=%s reason=%s" % (chat_id, joined, reason))


# ─────────────────────────── handlers ────────────────────────────
HELP = (
    "🎮 <b>FF Craftland Launcher</b>\n\n"
    "Bas <b>map code</b> bhej dein — baqi bot khud karega.\n\n"
    "<b>Commands</b>\n"
    "/run <code> [secs] [acc#] — custom run\n"
    "/accounts — saved accounts\n"
    "/add <uid> <password> — account add\n"
    "/del <uid> — account remove\n"
    "/time <secs> — default session\n"
    "/stop — current run band\n"
    "/help — ye message\n\n"
    "<b>Code format</b>\n"
    "<code>Q07D64</code> · 36-char craftland ID · <code>#FREEFIRE123</code>\n\n"
    "<i>%s · %s</i>"
) % (CFG["branding"], CFG["contact"])


def allowed(user_id):
    admins = CFG.get("admin_ids") or []
    return (not admins) or (user_id in admins)


async def handle(update):
    msg = update.get("message") or update.get("edited_message") or {}
    text = (msg.get("text") or "").strip()
    chat = (msg.get("chat") or {}).get("id")
    user = (msg.get("from") or {}).get("id")
    if not text or not chat:
        return
    if not allowed(user):
        await BOT.send(chat, "⛔ Ye bot private hai.")
        return

    low = text.lower()

    if low.startswith("/start") or low.startswith("/help"):
        await BOT.send(chat, HELP, parse_mode="HTML")
        return

    if low.startswith("/accounts"):
        if not ACCOUNTS:
            await BOT.send(chat, "Koi account nahi. <code>/add uid password</code>",
                           parse_mode="HTML")
            return
        rows = ["👤 <b>Accounts</b>"]
        for i, a in enumerate(ACCOUNTS, 1):
            rows.append("%d. <code>%s</code> · %s · %s" % (
                i, a["uid"], html.escape(a.get("nick") or "-"),
                html.escape(mask(a["password"]))))
        await BOT.send(chat, "\n".join(rows), parse_mode="HTML")
        return

    if low.startswith("/add"):
        parts = text.split()
        if len(parts) < 3:
            await BOT.send(chat, "Use: <code>/add 8570740156 PASSWORD</code>",
                           parse_mode="HTML")
            return
        uid, pw = parts[1], parts[2]
        if any(a["uid"] == uid for a in ACCOUNTS):
            await BOT.send(chat, "Ye UID pehle se added hai.")
            return
        ACCOUNTS.append({"uid": uid, "password": pw, "nick": "", "region": "IND"})
        save_json(ACCOUNTS_PATH, ACCOUNTS)
        await BOT.send(chat, "✅ Account add ho gaya: <code>%s</code>" % uid,
                       parse_mode="HTML")
        return

    if low.startswith("/del"):
        parts = text.split()
        if len(parts) < 2:
            await BOT.send(chat, "Use: <code>/del UID</code>", parse_mode="HTML")
            return
        uid = parts[1]
        before = len(ACCOUNTS)
        ACCOUNTS[:] = [a for a in ACCOUNTS if a["uid"] != uid]
        save_json(ACCOUNTS_PATH, ACCOUNTS)
        await BOT.send(chat, "🗑 Removed." if len(ACCOUNTS) < before else "UID nahi mila.")
        return

    if low.startswith("/time"):
        parts = text.split()
        if len(parts) < 2 or not parts[1].isdigit():
            await BOT.send(chat, "Use: <code>/time 120</code>", parse_mode="HTML")
            return
        secs = max(10, min(int(parts[1]), int(CFG["max_seconds"])))
        STATE["default_seconds"] = secs
        save_json(STATE_PATH, STATE)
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

    # /run or bare code
    parts = text.split()
    if low.startswith("/run"):
        parts = parts[1:]
        if not parts:
            await BOT.send(chat, "Use: <code>/run Q07D64 60 1</code>", parse_mode="HTML")
            return
    code = parts[0].lstrip("#")
    if not CODE_RE.match(code):
        await BOT.send(chat, "❓ Code samajh nahi aaya. Example: <code>Q07D64</code>",
                       parse_mode="HTML")
        return

    seconds = STATE.get("default_seconds", CFG["default_seconds"])
    acc_index = None
    for p in parts[1:]:
        if p.isdigit():
            if int(p) <= int(CFG["max_seconds"]) and acc_index is None and int(p) > 20:
                seconds = min(int(p), int(CFG["max_seconds"]))
            else:
                acc_index = int(p)

    account = pick_account(acc_index)
    if not account:
        await BOT.send(chat, "⚠️ Koi account saved nahi. <code>/add uid password</code>",
                       parse_mode="HTML")
        return
    if JOBS.locked():
        await BOT.send(chat, "⏳ Ek run pehle se chal raha hai — thoda intezar karein.")
        return

    asyncio.create_task(run_launcher(chat, code, seconds, account))


# ─────────────────────────── polling ────────────────────────────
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


async def health_server(port):
    from aiohttp import web

    async def health(_req):
        return web.json_response({
            "ok": True,
            "accounts": len(ACCOUNTS),
            "default_seconds": STATE.get("default_seconds", CFG["default_seconds"]),
            "running": bool(CURRENT.get("proc")),
        })

    app = web.Application()
    app.router.add_get("/", health)
    app.router.add_get("/health", health)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()
    log("health server on :%s" % port)
    return runner


async def main():
    token = (CFG.get("token") or "").strip()
    if not token:
        print("config.json me 'token' daalein (BotFather se).")
        return 1
    global BOT
    BOT = Tg(token)
    await BOT.start()
    me = await BOT.call("getMe")
    log("bot online: @%s" % ((me or {}).get("username")))
    log("accounts: %d | default: %ss | admins: %s" % (
        len(ACCOUNTS), STATE.get("default_seconds", CFG["default_seconds"]),
        CFG.get("admin_ids") or "everyone"))
    if ACCOUNTS_SEEDED:
        log("accounts seeded from env: %d" % len(ACCOUNTS))

    port = os.environ.get("PORT")
    if port:
        try:
            await health_server(int(port))
        except Exception as e:
            log("health server error: %s" % e)

    try:
        await poll()
    finally:
        await BOT.close()
    return 0


if __name__ == "__main__":
    BOT = None
    try:
        sys.exit(asyncio.run(main()))
    except KeyboardInterrupt:
        print("\nbye")
