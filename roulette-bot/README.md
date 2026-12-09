# Roulette analysis Telegram bot

Send a PHOTO of the history grid (or paste the numbers). The first number / top-left tile
is the LATEST, the last / bottom-right is the OLDEST. Replies with four sections:

1. History: chord diagram, steps clockwise from the previous number, steps distribution
2. Double dozen: coloured 20x5 grid, ranking of 1st+2nd / 2nd+3rd / 1st+3rd, win/loss grids,
   profit charts, then the same with a target and stop loss
3. Double column: same as 2
4. 4x double street: top 5 / last 5 of the 70 combinations, charts, CSV, then target / stop

Rules everywhere: 1 unit to start, x3 after a loss, back to 1 unit after a win, zero loses,
no table limit. Sections 2-4 are first run with NO target / stop loss, then the bonus
target +50 / stop loss -200 (override with `target=100 stop=300` in the message or caption).

## Variables (Railway -> Variables)
| name | needed | what |
|---|---|---|
| BOT_TOKEN | yes | from @BotFather |
| ANTHROPIC_API_KEY | for photos | from console.anthropic.com. Each photo is read 2-3 times |
| CLAUDE_MODEL | no | default `claude-sonnet-5-5` |
| STEALTH | no | `1` (default) neutral wording / colours, `0` normal wording |
| RING_LABELS | no | `wheel` (default) real wheel numbers, `positions` hides them |

## Deploy on Railway
Push this folder to GitHub -> Railway: New Project -> Deploy from GitHub -> add the
variables above. No port or domain needed (long polling). Run only ONE instance per token.

## Run locally
    pip install -r requirements.txt
    BOT_TOKEN=... ANTHROPIC_API_KEY=... python bot.py
