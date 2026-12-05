# Roulette analysis Telegram bot

Send 100 spins (0-36) -> get chord / steps / distribution charts, the 70
double-street combinations ranked (top 5 / last 5), a profit-vs-loss histogram
and profit-vs-rounds curves.

Strategy (edit the constants at the top of `double_street.py`):
4 non-overlapping double streets, 1 unit each, x3 after every losing round,
reset after a win, 5:1 payout, no target / stop loss / table limit.

## Deploy on Railway
1. Create a bot with @BotFather and copy the token.
2. Push this folder to a GitHub repo.
3. Railway -> New Project -> Deploy from GitHub repo.
4. Service -> Variables -> add `BOT_TOKEN`.
5. Deploy. No port or domain is needed (the bot uses long polling).

Only run ONE instance with the same token, otherwise Telegram returns a
"Conflict" error.

## Run locally
    pip install -r requirements.txt
    BOT_TOKEN=... python bot.py
