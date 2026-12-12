"""Double-street patterns + 3x martingale simulation.

A pattern is 11 bits, one per double street (six numbers each):
    bit 0 -> 1-6, bit 1 -> 4-9, bit 2 -> 7-12, ... bit 10 -> 31-36
Exactly four 1s, never two side by side (no overlap) -> 70 patterns.
The index (1..70) is the same one used in double_street_wheels.pdf.
"""
from dataclasses import dataclass, field

N_BITS, N_BETS = 11, 4

# ---- strategy settings (change here) ---------------------------------------
BASE_UNIT = 1      # stake per double street on the first round of a cycle
MULTIPLIER = 3     # stake is multiplied by this after every losing round
PAYOUT = 5         # a double street pays 5:1
# After a win the stake goes back to BASE_UNIT. No table limit.
# Main report: no target, no stop loss. The follow-up report uses these
# defaults (users can override with "target=NN stop=NN" in their message):
DEFAULT_TARGET = 50
DEFAULT_STOP_LOSS = 200
# -----------------------------------------------------------------------------

def covered_numbers(bits):
    nums = set()
    for i, b in enumerate(bits):
        if b:
            nums.update(range(3 * i + 1, 3 * i + 7))
    return nums


PATTERNS = [
    [1, 0, 0, 0, 0, 0, 1, 0, 1, 0, 1],
    [0, 0, 1, 0, 0, 0, 1, 0, 1, 0, 1],
    [0, 1, 0, 0, 0, 0, 1, 0, 1, 0, 1],
    [0, 0, 1, 0, 0, 1, 0, 1, 0, 0, 1],
    [0, 0, 0, 1, 0, 0, 1, 0, 1, 0, 1],
    [0, 0, 0, 1, 0, 1, 0, 1, 0, 1, 0],
    [1, 0, 0, 1, 0, 0, 1, 0, 0, 1, 0],
    [0, 0, 1, 0, 1, 0, 1, 0, 1, 0, 0],
    [1, 0, 1, 0, 0, 0, 0, 1, 0, 1, 0],
    [0, 1, 0, 0, 1, 0, 0, 1, 0, 1, 0],
    [0, 1, 0, 1, 0, 0, 1, 0, 0, 1, 0],
    [1, 0, 1, 0, 0, 0, 0, 0, 1, 0, 1],
    [1, 0, 0, 0, 0, 1, 0, 0, 1, 0, 1],
    [1, 0, 1, 0, 1, 0, 0, 0, 0, 0, 1],
    [0, 1, 0, 1, 0, 0, 1, 0, 0, 0, 1],
    [1, 0, 0, 1, 0, 0, 1, 0, 1, 0, 0],
    [0, 0, 0, 0, 1, 0, 1, 0, 1, 0, 1],
    [0, 0, 1, 0, 0, 1, 0, 0, 1, 0, 1],
    [0, 1, 0, 1, 0, 1, 0, 0, 0, 0, 1],
    [0, 1, 0, 1, 0, 0, 1, 0, 1, 0, 0],
    [1, 0, 1, 0, 0, 0, 0, 1, 0, 0, 1],
    [0, 1, 0, 0, 1, 0, 0, 1, 0, 0, 1],
    [0, 1, 0, 1, 0, 0, 0, 1, 0, 0, 1],
    [1, 0, 1, 0, 0, 1, 0, 0, 0, 0, 1],
    [1, 0, 1, 0, 0, 0, 1, 0, 1, 0, 0],
    [0, 1, 0, 0, 1, 0, 1, 0, 1, 0, 0],
    [1, 0, 0, 1, 0, 0, 0, 1, 0, 1, 0],
    [1, 0, 0, 0, 1, 0, 1, 0, 0, 0, 1],
    [0, 0, 0, 1, 0, 1, 0, 1, 0, 0, 1],
    [1, 0, 0, 1, 0, 0, 1, 0, 0, 0, 1],
    [1, 0, 0, 1, 0, 0, 0, 1, 0, 0, 1],
    [0, 0, 1, 0, 1, 0, 0, 0, 1, 0, 1],
    [1, 0, 0, 0, 1, 0, 1, 0, 0, 1, 0],
    [1, 0, 1, 0, 1, 0, 0, 0, 0, 1, 0],
    [0, 0, 1, 0, 0, 1, 0, 1, 0, 1, 0],
    [0, 1, 0, 1, 0, 0, 0, 1, 0, 1, 0],
    [0, 1, 0, 0, 1, 0, 0, 0, 1, 0, 1],
    [1, 0, 0, 0, 1, 0, 1, 0, 1, 0, 0],
    [1, 0, 0, 0, 0, 1, 0, 1, 0, 1, 0],
    [0, 1, 0, 0, 0, 1, 0, 0, 1, 0, 1],
    [0, 1, 0, 0, 0, 1, 0, 1, 0, 1, 0],
    [0, 1, 0, 1, 0, 1, 0, 0, 0, 1, 0],
    [1, 0, 1, 0, 0, 0, 1, 0, 0, 1, 0],
    [0, 1, 0, 0, 1, 0, 1, 0, 0, 1, 0],
    [0, 0, 1, 0, 1, 0, 0, 1, 0, 1, 0],
    [0, 0, 1, 0, 1, 0, 1, 0, 0, 1, 0],
    [1, 0, 1, 0, 0, 1, 0, 0, 1, 0, 0],
    [0, 0, 0, 1, 0, 1, 0, 0, 1, 0, 1],
    [1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 1],
    [1, 0, 0, 1, 0, 1, 0, 0, 0, 1, 0],
    [1, 0, 1, 0, 1, 0, 0, 1, 0, 0, 0],
    [1, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1],
    [0, 1, 0, 0, 1, 0, 1, 0, 0, 0, 1],
    [1, 0, 1, 0, 1, 0, 1, 0, 0, 0, 0],
    [0, 0, 1, 0, 1, 0, 0, 1, 0, 0, 1],
    [1, 0, 0, 1, 0, 0, 0, 0, 1, 0, 1],
    [1, 0, 0, 1, 0, 1, 0, 0, 1, 0, 0],
    [1, 0, 1, 0, 1, 0, 0, 0, 1, 0, 0],
    [0, 1, 0, 1, 0, 0, 0, 0, 1, 0, 1],
    [1, 0, 0, 0, 1, 0, 0, 1, 0, 0, 1],
    [1, 0, 0, 1, 0, 1, 0, 1, 0, 0, 0],
    [0, 1, 0, 0, 0, 1, 0, 1, 0, 0, 1],
    [1, 0, 1, 0, 0, 1, 0, 1, 0, 0, 0],
    [0, 1, 0, 1, 0, 1, 0, 1, 0, 0, 0],
    [1, 0, 1, 0, 0, 1, 0, 0, 0, 1, 0],
    [1, 0, 0, 0, 1, 0, 0, 1, 0, 1, 0],
    [0, 0, 1, 0, 1, 0, 1, 0, 0, 0, 1],
    [0, 1, 0, 1, 0, 1, 0, 0, 1, 0, 0],
    [1, 0, 0, 1, 0, 1, 0, 0, 0, 0, 1],
    [1, 0, 0, 0, 0, 1, 0, 1, 0, 0, 1],
]
assert len(PATTERNS) == 70


def bits_str(bits):
    return "".join(map(str, bits))


def streets_label(bits):
    return ", ".join(f"{3 * i + 1}-{3 * i + 6}" for i, b in enumerate(bits) if b)


@dataclass
class Result:
    index: int                       # 1..70
    bits: list
    profit: int
    rounds_won: int
    rounds_lost: int
    max_win_streak: int
    max_lose_streak: int
    max_stake: int                   # total stake on the table in one round
    max_stake_round: int             # first round that stake occurred (1-based)
    history: list = field(repr=False)  # cumulative profit, len = rounds played + 1
    exit_reason: str = None          # "target", "stop" or None (spins ran out)
    rounds_played: int = 0


def run(spins, cover, n_bets, payout, target=None, stop_loss=None):
    """Generic martingale run. `cover` = set of numbers that win, `n_bets` = number of
    equal bets placed each round, `payout` = X:1 on the winning bet.
    Returns the Result fields as a dict."""
    unit = BASE_UNIT
    profit = 0
    history = [0]
    won = lost = 0
    cw = cl = best_w = best_l = 0
    max_stake, max_round = 0, 0
    reason = None
    for r, s in enumerate(spins, 1):
        stake = unit * n_bets
        if stake > max_stake:
            max_stake, max_round = stake, r
        if s in cover:
            profit += payout * unit - (n_bets - 1) * unit
            won += 1
            cw += 1
            cl = 0
            unit = BASE_UNIT
        else:
            profit -= stake
            lost += 1
            cl += 1
            cw = 0
            unit *= MULTIPLIER
        best_w, best_l = max(best_w, cw), max(best_l, cl)
        history.append(profit)
        # checked after each round, so a big martingale loss can overshoot the stop
        if target is not None and profit >= target:
            reason = "target"
            break
        if stop_loss is not None and profit <= -stop_loss:
            reason = "stop"
            break
    return dict(profit=profit, rounds_won=won, rounds_lost=lost, max_win_streak=best_w,
                max_lose_streak=best_l, max_stake=max_stake, max_stake_round=max_round,
                history=history, exit_reason=reason, rounds_played=len(history) - 1)


def simulate(index, bits, spins, target=None, stop_loss=None):
    return Result(index, bits, **run(spins, covered_numbers(bits), N_BETS, PAYOUT,
                                     target, stop_loss))


def analyse(spins, target=None, stop_loss=None):
    """Run all 70 patterns. Returns results in PDF index order."""
    return [simulate(i, b, spins, target, stop_loss) for i, b in enumerate(PATTERNS, 1)]


def ranked(results):
    """Best profit first (ties -> lower PDF index first)."""
    return sorted(results, key=lambda r: (-r.profit, r.index))
