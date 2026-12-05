"""Roulette analysis Telegram bot (long polling, ready for Railway)."""
import asyncio
import csv
import io
import logging
import os
import re

from telegram import InputMediaPhoto, Update
from telegram.constants import ChatAction
from telegram.ext import Application, CommandHandler, ContextTypes, MessageHandler, filters

import charts
import double_street as ds
import skin
from skin import tr

logging.basicConfig(format="%(asctime)s %(levelname)s %(name)s: %(message)s", level=logging.INFO)
log = logging.getLogger("roulette-bot")

MIN_SPINS, MAX_SPINS = 10, 2000

HELP = (
    "Send me your spins (0-36) as one message, separated by spaces, commas or new lines.\n"
    "Example: 17 0 32 5 22 ... (100 numbers)\n\n"
    "I reply with:\n"
    "a) chord diagram, steps diagram and steps distribution\n"
    "b) all 70 double-street combinations: top 5 / last 5, plus a profit vs loss chart\n"
    "c) profit vs rounds for all 70 (top 5 green, last 5 red)\n"
    f"d) follow-up: the same 70 with a target of +{ds.DEFAULT_TARGET} and stop loss of "
    f"-{ds.DEFAULT_STOP_LOSS}. Change them by adding e.g. target=100 stop=300 to your message.\n\n"
    f"Strategy: 4 non-overlapping double streets, {ds.MULTIPLIER}x martingale on a loss, "
    "back to base stake on a win, no target, no stop loss, no table limit.\n"
    "Combination numbers (#1-#70) follow the wheels PDF."
)


def parse_limits(text):
    """Pull optional 'target=NN' / 'stop=NN' out of the message.
    Returns (remaining_text, target, stop_loss)."""
    found = {}

    def grab(m):
        k = m.group(1).lower()
        found["target" if k in ("target", "goal") else "stop"] = int(m.group(2))
        return " "

    rest = re.sub(r"\b(target|goal|stop|floor)\s*[=:]\s*(\d+)", grab, text, flags=re.I)
    target = found.get("target", ds.DEFAULT_TARGET)
    stop = found.get("stop", ds.DEFAULT_STOP_LOSS)
    if target <= 0 or stop <= 0:
        raise ValueError("target and stop must be positive numbers, e.g. target=50 stop=200")
    return rest, target, stop


def parse_spins(text):
    if re.search(r"[^\d\s,;|]", text):
        raise ValueError("Only numbers 0-36 separated by spaces, commas or new lines please.")
    spins = [int(x) for x in re.findall(r"\d+", text)]
    bad = sorted({s for s in spins if s > 36})
    if bad:
        raise ValueError(f"Numbers must be 0-36. Invalid: {', '.join(map(str, bad[:10]))}")
    if len(spins) < MIN_SPINS:
        raise ValueError(f"Need at least {MIN_SPINS} numbers (got {len(spins)}).")
    if len(spins) > MAX_SPINS:
        raise ValueError(f"Max {MAX_SPINS} numbers (got {len(spins)}).")
    return spins


def label(bits):
    return skin.groups(bits) if skin.STEALTH else ds.streets_label(bits)


def fmt(rank, r):
    return (
        f"{rank}) {ds.bits_str(r.bits)}  (#{r.index})\n"
        f"    {label(r.bits)}\n"
        f"    profit: {r.profit:+d}\n"
        f"    Rounds won: {r.rounds_won} / {r.rounds_won + r.rounds_lost}\n"
        f"    Highest win streak: {r.max_win_streak}\n"
        f"    Highest lose streak: {r.max_lose_streak}\n"
        f"    Highest stake: {r.max_stake} (on round {r.max_stake_round})"
    )


def one_line(r):
    how = {"target": f"target @ round {r.rounds_played}",
           "stop": f"stop loss @ round {r.rounds_played}",
           None: f"no exit, {r.rounds_played} rounds"}[r.exit_reason]
    return f"#{r.index} {ds.bits_str(r.bits)}  {r.profit:+d}  ({how})"


def _section(title, rs):
    if not rs:
        return ""
    return title + "\n" + "\n".join(f"{i}) {one_line(r)}" for i, r in enumerate(rs, 1)) + "\n\n"


def build_stops_report(spins, target, stop_loss):
    """Same 70 combinations, but a session ends at +target or -stop_loss."""
    results = ds.analyse(spins, target, stop_loss)
    rk = ds.ranked(results)
    n_win = sum(r.profit > 0 for r in results)
    n_loss = sum(r.profit < 0 for r in results)
    n_even = 70 - n_win - n_loss
    hit_t = [r for r in results if r.exit_reason == "target"]
    hit_s = [r for r in results if r.exit_reason == "stop"]
    none = [r for r in results if r.exit_reason is None]
    avg = lambda rs: f"{sum(r.rounds_played for r in rs) / len(rs):.0f}" if rs else "-"
    total = sum(r.profit for r in results)
    text = (
        f"TARGET +{target} / STOP LOSS -{stop_loss}  ({len(spins)} spins)\n\n"
        f"Profit: {n_win}   Loss: {n_loss}   Break-even: {n_even}   (of 70)\n\n"
        f"Hit target: {len(hit_t)} (avg round {avg(hit_t)})\n"
        f"Hit stop loss: {len(hit_s)} (avg round {avg(hit_s)})\n"
        f"Neither, ran out of spins: {len(none)}"
        + (f" ({sum(r.profit > 0 for r in none)} in profit, {sum(r.profit < 0 for r in none)} in loss)"
           if none else "") + "\n\n"
        f"Average profit per combination: {total / 70:+.1f}\n"
        f"Total across all 70: {total:+d}\n\n"
        + _section("Fastest to target", sorted(hit_t, key=lambda r: (r.rounds_played, r.index))[:5])
        + _section(f"Stopped out ({len(hit_s)}), worst first", sorted(hit_s, key=lambda r: r.profit)[:5])
        + "Stops are checked after each round, so a big martingale loss can finish below "
        f"-{stop_loss}."
    )
    return {
        "text": text,
        "pl": charts.profit_distribution(
            results, f"Target +{target} / stop -{stop_loss}: profit vs loss, all 70 combinations"),
        "curves": charts.profit_curves_stops(results, len(spins), target, stop_loss),
    }


def build_report(spins):
    """Heavy, blocking work. Run in a thread."""
    results = ds.analyse(spins)
    rk = ds.ranked(results)
    top, bottom = rk[:5], rk[-5:]
    n_win = sum(r.profit > 0 for r in results)
    n_loss = sum(r.profit < 0 for r in results)
    n_even = 70 - n_win - n_loss

    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow([tr(h) for h in ["rank", "index", "pattern", "double_streets", "profit", "rounds_won", "rounds_lost",
                "max_win_streak", "max_lose_streak", "max_stake", "max_stake_round"]])
    for i, r in enumerate(rk, 1):
        w.writerow([i, r.index, ds.bits_str(r.bits), label(r.bits), r.profit,
                    r.rounds_won, r.rounds_lost, r.max_win_streak, r.max_lose_streak,
                    r.max_stake, r.max_stake_round])

    return {
        "a": [charts.chord_wheel(spins), charts.chord_steps(spins), charts.steps_distribution(spins)],
        "top_text": "TOP 5\n\n" + "\n\n".join(fmt(i, r) for i, r in enumerate(top, 1)),
        "bottom_text": "LAST 5\n\n" + "\n\n".join(
            fmt(70 - len(bottom) + i, r) for i, r in enumerate(bottom, 1)),
        "summary": f"Of 70 combinations: {n_win} profited, {n_loss} lost, {n_even} break-even.",
        "pl": charts.profit_distribution(results),
        "curves": charts.profit_curves(results, top, bottom),
        "csv": buf.getvalue().encode("utf-8-sig"),
    }


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(skin.HELP_STEALTH if skin.STEALTH else "Roulette analyser\n\n" + HELP)


async def key(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Ring position -> number (only needed in stealth mode)."""
    rows = [f"{i + 1}={n}" for i, n in enumerate(charts.WHEEL)]
    await update.message.reply_text("Position = reading\n" + "  ".join(rows))


async def on_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.message
    try:
        text, target, stop_loss = parse_limits(msg.text)
        spins = parse_spins(text)
    except ValueError as e:
        await msg.reply_text(f"{e}\n\nSend /help for the format.")
        return
    chat = update.effective_chat
    try:
        await chat.send_action(ChatAction.UPLOAD_PHOTO)
        rep = await asyncio.to_thread(build_report, spins)
        rep2 = await asyncio.to_thread(build_stops_report, spins, target, stop_loss)

        note = "" if len(spins) == 100 else f" (note: {len(spins)} spins, not 100)"
        await msg.reply_media_group([
            InputMediaPhoto(rep["a"][0], caption=tr(f"a) chord, steps and distribution: {len(spins)} spins{note}")),
            InputMediaPhoto(rep["a"][1]),
            InputMediaPhoto(rep["a"][2]),
        ])
        await msg.reply_text(tr(rep["top_text"]))
        await msg.reply_text(tr(rep["bottom_text"]))
        await msg.reply_photo(rep["pl"], caption=tr("b) " + rep["summary"]))
        await msg.reply_photo(rep["curves"], caption=tr("c) profit vs rounds (symlog scale). Top 5 / last 5 highlighted."))
        await msg.reply_document(rep["csv"], filename=skin.CSV_NAME,
                                 caption=tr("Full ranking of all 70 combinations (no target / stop loss)"))

        # d) follow-up: with target and stop loss
        await msg.reply_text(tr(rep2["text"]))
        await msg.reply_media_group([
            InputMediaPhoto(rep2["pl"], caption=tr(f"d) target +{target} / stop loss -{stop_loss}")),
            InputMediaPhoto(rep2["curves"]),
        ])
    except Exception:
        log.exception("report failed")
        await msg.reply_text("Something went wrong while building the report. Please try again.")


def main():
    token = os.environ.get("BOT_TOKEN")
    if not token:
        raise SystemExit("Set the BOT_TOKEN environment variable (from @BotFather).")
    app = Application.builder().token(token).concurrent_updates(True).build()
    app.add_handler(CommandHandler(["start", "help"], start))
    app.add_handler(CommandHandler("key", key))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_text))
    log.info("Bot started (polling)")
    app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
