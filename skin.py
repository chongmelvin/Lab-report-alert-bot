"""Stealth skin: neutral wording and colours so output doesn't read as roulette.

STEALTH=1 (default)  neutral "readings log" look
STEALTH=0            original wording and black/white charts
Edit WORDS to change the vocabulary. Longer phrases come first on purpose.
"""
import os
import re

STEALTH = os.environ.get("STEALTH", "1") != "0"

WORDS = [
    ("DOUBLE DOZEN", "BAND PAIR"), ("DOUBLE COLUMN", "LANE PAIR"),
    ("Double dozen", "Band pair"), ("double dozen", "band pair"), ("dozen", "band"),
    ("Double column", "Lane pair"), ("double column", "lane pair"), ("column", "lane"),
    ("TOP 5", "HIGHEST 5"), ("LAST 5", "LOWEST 5"),
    ("Roulette: ", ""), ("roulette", "log"),
    ("Profit vs loss", "Gain vs dip"), ("profit vs loss", "gain vs dip"),
    ("Highest win streak", "Longest hit run"), ("Highest lose streak", "Longest miss run"),
    ("Highest stake", "Peak load"), ("max_stake_round", "peak_entry"), ("max_stake", "peak_load"),
    ("max_win_streak", "hit_run"), ("max_lose_streak", "miss_run"),
    ("Rounds won", "Hits"), ("rounds_won", "hits"), ("rounds_lost", "misses"),
    ("STOP LOSS", "FLOOR"), ("stop loss", "floor"), ("Stops are", "Limits are"),
    ("TARGET", "GOAL"), ("target", "goal"),
    ("double_streets", "groups"), ("double streets", "groups"), ("double-street", "group"),
    ("in profit", "up"), ("in loss", "down"),
    ("profited", "gained"), ("lost", "dipped"),
    ("Profit:", "Gain:"), ("Loss:", "Dip:"), ("Break-even", "Flat"), ("break-even", "flat"),
    ("Profit", "Score"), ("profit", "score"), ("loss", "dip"),
    ("combinations", "sets"), ("combination", "set"),
    ("wheel order", "ring order"), ("wheel", "ring"),
    ("spins", "readings"), ("spin", "reading"),
    ("rounds", "entries"), ("Round", "Entry"), ("round", "entry"),
    ("martingale", "ramp"), ("stake", "load"), ("streak", "run"),
]

CSV_NAME = "log_export.csv" if STEALTH else "all_70_results.csv"

HELP_STEALTH = (
    "Field Notes Logger\n\n"
    "Send a photo of the readings grid (best as a file, so it isn't compressed) or paste the "
    "readings as text (0-36). The first reading is the latest, the last is the oldest, like "
    "the grid on screen. For text in the other direction add 'oldest first'.\n\n"
    "I send back four sections: history charts, two paired-band analyses, and the ranking of "
    "the 70 grouping sets, each with a goal/floor follow-up.\n\n"
    "Optional: add goal=50 floor=200 to the message or photo caption to change the limits. "
    "/key shows ring positions if RING_LABELS=positions."
)

if STEALTH:
    INK, ZERO = "#2f4b66", "#2f4b66"          # no highlighted zero pocket
    POS, NEG = "#2a9d8f", "#e9a23b"
    GOOD = ["#146c63", "#1f8a7e", "#2a9d8f", "#5bbcb0", "#92d3cb"]
    BAD = ["#9a5b08", "#c47a12", "#e9a23b", "#f0bc6c", "#f6d49f"]
else:
    INK, ZERO = "black", "#999999"
    POS, NEG = "#2e9e5b", "#d64545"
    GOOD = ["#0b6b35", "#1f8a4c", "#37a862", "#5bc183", "#8ad7a8"]
    BAD = ["#8c1c1c", "#b32a2a", "#d64545", "#e86f6f", "#f29a9a"]


def tr(text):
    """Translate outgoing text into the active vocabulary."""
    if not STEALTH:
        return text
    for a, b in WORDS:
        text = text.replace(a, b)
    return text


def groups(bits):
    """Label for the covered groups: letters A-K instead of 1-6, 4-9, ..."""
    return " ".join(chr(65 + i) for i, b in enumerate(bits) if b)


# RING_LABELS=wheel (default): real roulette numbers in wheel order (0, 32, 15, ...)
# RING_LABELS=positions: 1-37, hides the wheel layout
RING_LABELS = os.environ.get("RING_LABELS", "wheel")


def ring_labels(wheel):
    if RING_LABELS == "positions":
        return [str(i + 1) for i in range(len(wheel))]
    return wheel
