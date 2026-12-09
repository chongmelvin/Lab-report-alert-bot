"""Double dozen / double column bets, same martingale rules as the double streets.

Two of the three dozens (or columns) are covered, 1 unit on each (2 units a round).
A winning dozen/column pays 2:1, so a win nets +1 unit and a loss costs 2 units.
Zero loses every one of these bets. 1 unit start, x3 after a loss, reset on a win.
"""
import double_street as ds

N_BETS, PAYOUT = 2, 2
COMBOS = [(1, 2), (2, 3), (1, 3)]
ORD = {1: "1st", 2: "2nd", 3: "3rd"}

KINDS = {
    "dozen": dict(title="Double dozen", unit="dozen"),
    "column": dict(title="Double column", unit="column"),
}


def group_of(kind, n):
    """0 for zero, otherwise 1-3 (which dozen / column the number is in)."""
    if n == 0:
        return 0
    return (n - 1) // 12 + 1 if kind == "dozen" else (n - 1) % 3 + 1


def covered(kind, combo):
    return {n for n in range(1, 37) if group_of(kind, n) in combo}


def combo_name(kind, combo):
    return f"{ORD[combo[0]]} + {ORD[combo[1]]} {KINDS[kind]['unit']}"


def analyse(spins, kind, target=None, stop_loss=None):
    """spins in chronological order (oldest first). Results in COMBOS order, index 1-3."""
    out = []
    for i, combo in enumerate(COMBOS, 1):
        d = ds.run(spins, covered(kind, combo), N_BETS, PAYOUT, target, stop_loss)
        out.append(ds.Result(i, combo, **d))
    return out


def win_flags(numbers, kind, combo):
    cov = covered(kind, combo)
    return [n in cov for n in numbers]
