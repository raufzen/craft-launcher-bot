# FF Craftland Launcher Bot

Telegram bot: user sends a **map code**, the bot generates a **fresh guest
account** for that request (nothing is stored), logs in, sends MATCH-START and
joins the room.

- Bot: `@Rxepshatxx_bot`
- Service: `https://craft-launcher-bot.onrender.com` (`/health`)

## Flow

```
user → map code
  → quota check (free runs/day, then credits)
  → gen/gen_cli.py  (new guest account, level 2)
  → launcher/run_match.py (login → MATCH-START → UDP join)
  → result message
```

## Files

```
tg_bot.py              Telegram bot (long polling, credits/quota, health)
gen/guest_gen.py       guest account generator (from Guest_gen.zip)
gen/gen_cli.py         one-shot generator → single JSON line
launcher/main.py       single match launcher
launcher/NG.py         bulk launcher (not wired)
launcher/protocol.py   FF protocol
launcher/run_match.py  CLI wrapper + OAuth IP probe/retry
```

## Env

| Var | Default | Meaning |
|---|---|---|
| `TELEGRAM_TOKEN` | — | bot token |
| `ADMIN_IDS` | — | comma separated; admins are unlimited |
| `FREE_DAILY` | 3 | free runs per user per day |
| `MAX_SECONDS` | 900 | max session length |
| `DAILY_GEN_CAP` | 60 | global account generation cap/day |
| `DATA_REPO` | — | `owner/repo` GitHub data store (pool + state) |
| `GITHUB_TOKEN` | — | token with contents write access to `DATA_REPO` |
| `DATA_BRANCH` | `main` | branch inside the data store |

## Commands

| Command | Who | What |
|---|---|---|
| `<code>` | all | run with a fresh account |
| `/run CODE 300` | all | custom session |
| `/credits` | all | free left + credits |
| `/time 120` | all | default session |
| `/stop` | all | kill current run |
| `/credit <uid> <n>` | admin | add credits |
| `/addacc UID PASS` | admin | import accounts (one per line, bulk paste) |
| `/stats` | admin | usage |
| `/help` | all | menu |

## Notes

- Accounts are **never saved per user**: each run takes the next unused account
  from the pool (`pool_accounts.json` locally / `ACCOUNT_POOL[_N]` env on Render,
  overridden by `pool.json` in the data repo).
- The pool is refilled with `gen/refill.py <target>` (slow, polite rate) or
  `gen/batch.py`; both push to the data repo so the bot picks new accounts up
  within ~4 minutes without a redeploy.
- Garena limits guest registration to roughly 4 accounts per IP, then answers
  `429 error_too_many_requests` — that is why large batches fail.
- On Render's datacenter IP the generator is usually blocked, which is why the
  bot prefers the pre-loaded pool.
- Quota: free runs per day, then 1 credit per run (admin can credit).
- State (`users.json`, `state.json`) is mirrored to `DATA_REPO` (`state.json`)
  because Render free has no persistent disk; the used-account index therefore
  survives deploys/restarts.
- `run_match.py` probes the OAuth host IPs with a real request and retries once
  on a different IP; the current servers answer `cmd=176` with an empty body,
  which is treated as a successful join.
