# FF Craftland Launcher Bot

Telegram bot: user sends only a **map code**, the bot logs in with a saved
account, sends MATCH-START and joins the room.

```
CRAFT_LAUNCHER_BOT/
├── tg_bot.py          # Telegram bot (long polling, aiohttp only)
├── config.json        # token, admins, defaults
├── accounts.json      # saved uid/password
├── state.json         # created at runtime
└── launcher/          # original tool + CLI wrapper
    ├── main.py        # single match (uid → match-start → UDP join)
    ├── NG.py          # bulk launcher
    ├── protocol.py
    ├── constants.py
    └── run_match.py   # CLI wrapper used by the bot (+ OAuth DNS pin)
```

## Setup

1. Put the bot token in `config.json`:
   ```json
   "token": "123456:ABC..."
   ```
2. Add your Telegram ID to `admin_ids` (already set to `8964474291`).
   Empty list = anybody can use it.
3. Start:
   ```bash
   cd /data/user/0/ai.antigem/files/home/CRAFT_LAUNCHER_BOT
   python3 -u tg_bot.py
   ```

## Bot usage

| Action | How |
|---|---|
| Run a room | just send the code: `Q07D64` |
| Custom | `/run Q07D64 300 2` (code, seconds, account #) |
| Accounts | `/accounts` · `/add 8570740156 PASS` · `/del 8570740156` |
| Default session | `/time 120` |
| Stop | `/stop` |

## What the bot reports

```
✅ JOINED            → cmd=176 aaya, account room me hai
❌ Join nahi hua     → wajah ke saath:
   · no UDP server           → room band / code invalid
   · HELLO echo not received → server ne jawab nahi diya
   · cmd=176 never arrived   → handshake adhoora (protocol outdated)
```

## Notes

- Only one run at a time (launcher sessions are long).
- The OAuth host `100067.connect.garena.com` resolves to an unreachable IP on
  some networks; `run_match.py` probes the known IPs with a real TLS+HTTP
  request and pins the first one that answers.
- `NG.py` (bulk, up to 600 matches) is **not** wired into the bot.
