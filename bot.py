"""Roulette analysis Telegram bot (long polling, ready for Railway).

Input: a photo of the history grid, or the numbers as text. Both are read the way the
casino screen shows them: the FIRST number is the latest, the LAST is the oldest.
Replies with 4 sections: history, double dozen, double column, 4x double street.
"""
import asyncio
import csv
import io
import logging
import os
import re

from telegram import InputMediaPhoto, Update
from telegram.constants import ChatAction
from telegram.ext import Application, CommandHandler, ContextTypes, MessageHandler, filters

import bands
import charts
import double_street as ds
import skin
import vision
from skin import tr

logging.basicConfig(format="%(asctime)s %(levelname)s %(name)s: %(message)s", level=logging.INFO)
log = logging.getLogger("roulette-bot")

MIN_SPINS, MAX_SPINS = 10, 2000
PAUSE = 0.4   # seconds between messages (Telegram per-chat rate limit)

HELP = (
    "Send me the history either as a PHOTO of the grid (best sent as a file/document so "
    "Telegram doesn't compress it) or as text: numbers 0-36 separated by spaces, commas or "
    "new lines.\n\n"
    "Order: the first number is the LATEST and the last is the OLDEST, exactly like the grid "
    "on the screen (top-left = latest). For text in the other direction add 'oldest first'.\n\n"
    "I reply with 4 sections:\n"
    "1) history analysis: chord diagram, steps chart, steps distribution\n"
    "2) double dozen: coloured grid, ranking, win/loss grids, profit charts, then target/stop\n"
    "3) double column: the same\n"
    "4) 4x double street: top 5 / last 5 of all 70, charts, then target/stop\n\n"
    f"Rules: 1 unit to start, x{ds.MULTIPLIER} after a loss, back to 1 unit after a win, "
    "no target / stop loss / table limit (the target/stop part is a bonus after each section).\n"
    f"Default target +{ds.DEFAULT_TARGET}, stop loss -{ds.DEFAULT_STOP_LOSS}; "
    "change with target=100 stop=300 in the message or photo caption."
)


# ------------------------------------------------------------------ parsing
def parse_limits(text):
    """Pull optional 'target=NN' / 'stop=NN' out of the message.
    Returns (remaining_text, target, stop_loss)."""
    found = {}

    def grab(m):
        k = m.group(1).lower()
        found["target" if k in ("target", "goal") else "stop"] = int(m.group(2))
        return " "

    rest = re.sub(r"\b(target|goal|stop|floor)\s*[=:]\s*(\d+)", grab, text or "", flags=re.I)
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


def parse_text(text):
    """Returns (numbers newest-first, target, stop_loss)."""
    oldest_first = bool(re.search(r"\boldest\s*first\b", text, re.I))
    text = re.sub(r"\b(oldest|newest|latest)\s*first\b", " ", text, flags=re.I)
    rest, target, stop = parse_limits(text)
    nums = parse_spins(rest)
    return (nums[::-1] if oldest_first else nums), target, stop


# ------------------------------------------------------------------ text formats
def label(bits):
    return skin.groups(bits) if skin.STEALTH else ds.streets_label(bits)


def fmt_generic(rank, r, head, sub=None):
    lines = [f"{rank}) {head}"]
    if sub:
        lines.append(f"    {sub}")
    lines += [
        f"    profit: {r.profit:+d}",
        f"    Rounds won: {r.rounds_won} / {r.rounds_won + r.rounds_lost}",
        f"    Highest win streak: {r.max_win_streak}",
        f"    Highest lose streak: {r.max_lose_streak}",
        f"    Highest stake: {r.max_stake} (on round {r.max_stake_round})",
    ]
    return "\n".join(lines)


def fmt(rank, r):
    return fmt_generic(rank, r, f"{ds.bits_str(r.bits)}  (#{r.index})", label(r.bits))


def how(r):
    return {"target": f"target @ round {r.rounds_played}",
            "stop": f"stop loss @ round {r.rounds_played}",
            None: f"no exit, {r.rounds_played} rounds"}[r.exit_reason]


def one_line(r):
    return f"#{r.index} {ds.bits_str(r.bits)}  {r.profit:+d}  ({how(r)})"


def _section(title, rs):
    if not rs:
        return ""
    return title + "\n" + "\n".join(f"{i}) {one_line(r)}" for i, r in enumerate(rs, 1)) + "\n\n"


# ------------------------------------------------------------------ section 1
def build_history(spins):
    """spins: chronological (oldest first)."""
    return [charts.chord_wheel(spins), charts.chord_steps(spins), charts.steps_distribution(spins)]


# ------------------------------------------------------------------ sections 2 and 3
def build_bands(newest_first, kind, target, stop_loss):
    """Double dozen (kind='dozen') or double column (kind='column')."""
    spins = newest_first[::-1]                       # chronological for the simulator
    n = len(spins)
    k = bands.KINDS[kind]
    unit = k["unit"]
    names = {i: bands.combo_name(kind, c) for i, c in enumerate(bands.COMBOS, 1)}
    group_names = {g: f"{bands.ORD[g]} {unit}" for g in (1, 2, 3)}

    res = bands.analyse(spins, kind)                 # no target / stop
    rk = ds.ranked(res)
    res2 = bands.analyse(spins, kind, target, stop_loss)

    grid = charts.group_grid(newest_first, kind, bands.group_of, group_names,
                             f"{k['title']}: numbers by {unit}")
    rank_text = (
        f"{k['title'].upper()}: no target, no stop loss\n"
        f"{n} spins, 1 unit on each of 2 {unit}s, x{ds.MULTIPLIER} after a loss\n\n"
        + "\n\n".join(fmt_generic(i, r, names[r.index]) for i, r in enumerate(rk, 1))
    )
    wl = []
    for i, r in enumerate(rk, 1):
        flags = bands.win_flags(newest_first, kind, r.bits)
        wl.append(charts.winloss_grid(
            newest_first, flags,
            f"#{i} {names[r.index]}: {sum(flags)} wins / {n - sum(flags)} losses"))
    dist = charts.band_profit_bars(res, names, f"{k['title']}: final profit by combination")
    curves = charts.band_curves(res, names, n, f"{k['title']}: profit over rounds")

    order = sorted(res2, key=lambda r: (0 if r.exit_reason == "target" else
                                         1 if r.exit_reason is None else 2,
                                         -r.profit if r.exit_reason is None else r.rounds_played))
    hit = sum(r.exit_reason == "target" for r in res2)
    goal_text = (
        f"{k['title'].upper()}: TARGET +{target} / STOP LOSS -{stop_loss}\n\n"
        f"{hit} of 3 combinations reached the target.\n\n"
        "Fastest to target first\n"
        + "\n".join(f"{i}) {names[r.index]}: {r.profit:+d}  ({how(r)})" for i, r in enumerate(order, 1))
        + f"\n\nStops are checked after each round, so a big martingale loss can finish below -{stop_loss}."
    )
    dist2 = charts.band_profit_bars(res2, names, f"{k['title']}: final profit, target +{target} / stop -{stop_loss}",
                                    target, stop_loss)
    curves2 = charts.band_curves(res2, names, n, f"{k['title']}: profit over rounds, target +{target} / stop -{stop_loss}",
                                 target, stop_loss)
    return dict(grid=grid, rank_text=rank_text, wl=wl, dist=dist, curves=curves,
                goal_text=goal_text, dist2=dist2, curves2=curves2)


# ------------------------------------------------------------------ section 4
def build_report(spins):
    """4x double streets, no target / stop loss. Heavy, blocking work."""
    results = ds.analyse(spins)
    rk = ds.ranked(results)
    top, bottom = rk[:5], rk[-5:]
    n_win = sum(r.profit > 0 for r in results)
    n_loss = sum(r.profit < 0 for r in results)
    n_even = 70 - n_win - n_loss

    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow([tr(h) for h in ["rank", "index", "pattern", "double_streets", "profit", "rounds_won",
                                "rounds_lost", "max_win_streak", "max_lose_streak", "max_stake",
                                "max_stake_round"]])
    for i, r in enumerate(rk, 1):
        w.writerow([i, r.index, ds.bits_str(r.bits), label(r.bits), r.profit,
                    r.rounds_won, r.rounds_lost, r.max_win_streak, r.max_lose_streak,
                    r.max_stake, r.max_stake_round])

    return {
        "top_text": "TOP 5\n\n" + "\n\n".join(fmt(i, r) for i, r in enumerate(top, 1)),
        "bottom_text": "LAST 5\n\n" + "\n\n".join(
            fmt(70 - len(bottom) + i, r) for i, r in enumerate(bottom, 1)),
        "summary": f"Of 70 combinations: {n_win} profited, {n_loss} lost, {n_even} break-even.",
        "pl": charts.profit_distribution(results),
        "curves": charts.profit_curves(results, top, bottom),
        "csv": buf.getvalue().encode("utf-8-sig"),
    }


def build_stops_report(spins, target, stop_loss):
    """Same 70 combinations, but a session ends at +target or -stop_loss."""
    results = ds.analyse(spins, target, stop_loss)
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


# ------------------------------------------------------------------ sending
async def pause():
    await asyncio.sleep(PAUSE)


async def send_text(msg, text, **kw):
    await msg.reply_text(tr(text), **kw)
    await pause()


async def send_album(msg, images, caption=None):
    media = [InputMediaPhoto(img, caption=tr(caption) if (i == 0 and caption) else None)
             for i, img in enumerate(images)]
    await msg.reply_media_group(media)
    await pause()


async def send_photo(msg, img, caption=None):
    await msg.reply_photo(img, caption=tr(caption) if caption else None)
    await pause()


async def run_pipeline(msg, newest_first, target, stop_loss):
    n = len(newest_first)
    spins = newest_first[::-1]                      # chronological for the simulator

    note = "" if n == 100 else f" (note: {n} numbers, not 100)"

    # ---- section 1
    await send_text(msg, f"SECTION 1: history analysis ({n} spins){note}")
    await send_album(msg, await asyncio.to_thread(build_history, spins),
                     "Chord diagram, steps clockwise from the previous reading, steps distribution")

    # ---- sections 2 and 3
    for num, kind in ((2, "dozen"), (3, "column")):
        title = bands.KINDS[kind]["title"]
        await send_text(msg, f"SECTION {num}: {title.lower()} analysis")
        b = await asyncio.to_thread(build_bands, newest_first, kind, target, stop_loss)
        await send_photo(msg, b["grid"], f"{title}: latest top-left, oldest bottom-right")
        await send_text(msg, b["rank_text"])
        await send_album(msg, b["wl"], "Win / loss per combination (best first, zero = loss)")
        await send_album(msg, [b["dist"], b["curves"]], "Profit distribution and profit over rounds")
        await send_text(msg, b["goal_text"])
        await send_album(msg, [b["dist2"], b["curves2"]],
                         f"With target +{target} / stop loss -{stop_loss}")

    # ---- section 4
    await send_text(msg, "SECTION 4: 4x double street")
    rep = await asyncio.to_thread(build_report, spins)
    await send_text(msg, rep["top_text"])
    await send_text(msg, rep["bottom_text"])
    await send_photo(msg, rep["pl"], "Profit vs loss. " + rep["summary"])
    await send_photo(msg, rep["curves"], "Profit vs rounds (symlog scale). Top 5 / last 5 highlighted.")
    await msg.reply_document(rep["csv"], filename=skin.CSV_NAME,
                             caption=tr("Full ranking of all 70 combinations (no target / stop loss)"))
    await pause()
    rep2 = await asyncio.to_thread(build_stops_report, spins, target, stop_loss)
    await send_text(msg, rep2["text"])
    await send_album(msg, [rep2["pl"], rep2["curves"]], f"With target +{target} / stop loss -{stop_loss}")


# ------------------------------------------------------------------ handlers
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(skin.HELP_STEALTH if skin.STEALTH else "Roulette analyser\n\n" + HELP)


async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(tr(HELP))


async def key(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Ring position -> number (only needed with RING_LABELS=positions)."""
    rows = [f"{i + 1}={n}" for i, n in enumerate(charts.WHEEL)]
    await update.message.reply_text("Position = reading\n" + "  ".join(rows))


async def on_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.message
    try:
        nf, target, stop_loss = parse_text(msg.text)
    except ValueError as e:
        await msg.reply_text(f"{e}\n\nSend /help for the format.")
        return
    try:
        await run_pipeline(msg, nf, target, stop_loss)
    except Exception:
        log.exception("report failed")
        await msg.reply_text("Something went wrong while building the report. Please try again.")


async def on_image(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.message
    if not os.environ.get("ANTHROPIC_API_KEY"):
        await msg.reply_text("Photo reading isn't set up yet (ANTHROPIC_API_KEY is missing). "
                             "You can still paste the numbers as text.")
        return
    try:
        _, target, stop_loss = parse_limits(msg.caption or "")
    except ValueError as e:
        await msg.reply_text(str(e))
        return
    try:
        await msg.chat.send_action(ChatAction.TYPING)
        tg_file = await (msg.photo[-1] if msg.photo else msg.document).get_file()
        data = bytes(await tg_file.download_as_bytearray())
        await msg.reply_text("Reading the grid...")
        nf, unsure = await vision.read_grid(data)
    except vision.GridError as e:
        await msg.reply_text(str(e))
        return
    except Exception:
        log.exception("reading the image failed")
        await msg.reply_text("I couldn't read that image. Please try again, or paste the numbers as text.")
        return

    cols = vision.COLS
    rows = [nf[i:i + cols] for i in range(0, len(nf), cols)]
    grid_txt = "\n".join(" ".join(f"{v:>2}" for v in row) for row in rows)
    warn = ""
    if unsure:
        shown = ", ".join(vision.describe_pos(i) for i in unsure[:8])
        warn = (f"\n\nPlease double-check these tiles, the readings disagreed: {shown}"
                + (" ..." if len(unsure) > 8 else "") + ". If one is wrong, paste the numbers as text.")
    await msg.reply_text(
        f"<pre>{grid_txt}</pre>\nRead {len(nf)} numbers. Latest: {nf[0]}. "
        f"Last 3 (oldest): {', '.join(map(str, nf[-3:]))}.{warn}", parse_mode="HTML")
    try:
        await run_pipeline(msg, nf, target, stop_loss)
    except Exception:
        log.exception("report failed")
        await msg.reply_text("Something went wrong while building the report. Please try again.")


def main():
    token = os.environ.get("BOT_TOKEN")
    if not token:
        raise SystemExit("Set the BOT_TOKEN environment variable (from @BotFather).")
    app = Application.builder().token(token).concurrent_updates(True).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_cmd))
    app.add_handler(CommandHandler("key", key))
    app.add_handler(MessageHandler(filters.PHOTO | filters.Document.IMAGE, on_image))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_text))
    log.info("Bot started (polling)")
    app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
