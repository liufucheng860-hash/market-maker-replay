"""Calibrate a blind control on one Nasdaq AAPL opening window, test on another."""
from argparse import ArgumentParser
from csv import reader
from pathlib import Path

from participation import BlindWiden, choose, metrics, shares
from replay import Policy, run, stamp

BEGIN, END = stamp("34205"), stamp("34380")
GRID = tuple(i / 10 for i in range(11))


def rows(path):
    with open(path, newline="") as stream:
        for values in reader(stream):
            ts, typ, oid, qty, price, side, *depth = map(int, values)
            if len(depth) != 40 or ts >= END:
                raise ValueError("expected an AAPL opening-window export")
            yield ts, typ, oid, qty, price, side, tuple(depth)


def load_windows(training, holdout):
    """Reject aliases and copied exports before fitting either control."""
    if Path(training).samefile(holdout):
        raise ValueError("training and test must be different sessions")
    train, test = tuple(rows(training)), tuple(rows(holdout))
    for day in (train, test):
        if not day or day[0][0] >= BEGIN or day[-1][0] < END-stamp("1"):
            raise ValueError("needs pre-open book warm-up and a complete 09:30:05–09:33 ET window")
    # Compare the parsed rows rather than paths or raw CSV bytes: a renamed
    # or reformatted copy is still the calibration session.
    if train == test:
        raise ValueError("training and test contain identical event rows; use different sessions")
    return train, test


def main():
    p = ArgumentParser(description=__doc__)
    p.add_argument("training")
    p.add_argument("test")
    args = p.parse_args()
    try:
        train, test = load_windows(args.training, args.test)
    except (OSError, ValueError) as err:
        p.error(str(err))
    flow = Policy("inventory+flow")
    controls = [BlindWiden(v) for v in GRID]
    run(train, policies=[flow, *controls], quote_from=BEGIN)
    target = shares(flow)
    if not target:
        p.error("zero calibration shares")
    grid = [(c.probability, shares(c)) for c in controls]
    probability = choose(target, grid)
    print(f"Training flow shares={target}; grid={grid}; frozen p={probability:.1f}")
    policies, ts, mids = run(test, policies=[
        Policy("inventory"), Policy("inventory+flow"), BlindWiden(probability)
    ], quote_from=BEGIN)
    n = sum(t >= BEGIN and typ == 4 for t, typ, *_ in test)
    if not n:
        p.error("zero visible executions")
    print(f"Holdout: {n:,} displayed executions; 09:30:05–09:33 ET")
    for q in policies:
        m = metrics(q, ts, mids, n)
        print(f'{q.name}: shares={m["shares"]} scored={m["scored"]} bad={m["rate"]:.1%} '
              f'markout={m["markout"]:+.3f}c/share net_marked_pnl=${m["pnl"]:+.2f}')
    gap = shares(policies[2])/shares(policies[1])-1 if shares(policies[1]) else float("nan")
    print(f"Holdout blind vs flow share gap={gap:+.1%}; no holdout recalibration.")


if __name__ == "__main__":
    main()
