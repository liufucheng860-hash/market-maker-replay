"""Training-only flow-blind persistence control for the two ITCH windows."""
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path
from random import Random

from itch_open_check import BEGIN, END, GRID, rows
from participation import BlindWiden, choose, metrics, shares
from replay import CAP, LOT, PERIOD, TICK, Policy, run, stamp

SEED = 23


class Tracked:
    """Count order insertions (including replacements), not desired quote updates."""
    placements = 0

    def arrive(self, ts, levels, book):
        if self.pending is None or self.pending[0] > ts:
            return
        old = tuple(self.quotes.values())
        super().arrive(ts, levels, book)
        self.placements += sum(not any(q is prev for prev in old) for q in self.quotes.values())


class TrackedPolicy(Tracked, Policy):
    pass


class TrainingFlow(TrackedPolicy):
    def __init__(self):
        super().__init__("inventory+flow")
        self.states = []

    def decide(self, ts, levels, flow):
        if ts >= self.next:
            self.states.append(None if levels is None else
                               (-1 if flow > .25 else 1 if flow < -.25 else 0))
        super().decide(ts, levels, flow)


class TrackedBlind(Tracked, BlindWiden):
    pass


def persistence(states):
    """Fit lazy redraw persistence using adjacent valid training decisions."""
    counts = Counter(s for s in states if s is not None)
    total = counts.total()
    pairs = [(a, b) for a, b in zip(states, states[1:])
             if a is not None and b is not None]
    if not total or not pairs:
        raise ValueError("not enough valid calibration decisions")
    independent = sum((n/total)**2 for n in counts.values())
    observed = sum(a == b for a, b in pairs) / len(pairs)
    return max(0., min(1., (observed-independent)/(1-independent))) if independent < 1 else 0.


class PersistentBlind(TrackedPolicy):
    """Redraw from {-1, 0, 1} with probability 1-rho; never consume order flow."""
    def __init__(self, probability, rho, seed=SEED):
        super().__init__("persistent blind")
        if not 0 <= probability <= 1 or not 0 <= rho <= 1:
            raise ValueError("probability and rho must lie in [0, 1]")
        self.probability = probability
        self.rho = rho
        self.rng = Random(seed)
        self.state = None

    def draw(self):
        if self.state is None or self.rng.random() >= self.rho:
            self.state = self.rng.choice((-1, 1)) if self.rng.random() < self.probability else 0
        return self.state

    def decide(self, ts, levels, _flow):
        if ts < self.next:
            return
        self.next = ts + PERIOD
        q = {}
        if levels is not None:
            widened = self.draw()
            for side, best in ((1, max(levels[1])), (-1, min(levels[-1]))):
                if side * self.pos + LOT <= CAP:
                    away = side * self.pos >= 30 or side == widened
                    q[side] = best - side * TICK * away
        else:
            self.state = None
        self.pending = ts + self.latency, q


def experiment(train, test, decompose=False):
    flow = TrainingFlow()
    run(train, policies=[flow], quote_from=BEGIN)
    target = shares(flow)
    if not target:
        raise ValueError("zero calibration shares")
    rho = persistence(flow.states)
    iid = [TrackedBlind(p) for p in GRID]
    sticky = [PersistentBlind(p, rho) for p in GRID]
    run(train, policies=[*iid, *sticky], quote_from=BEGIN)
    print(f"Training flow shares={target}; placements={flow.placements}; frozen rho={rho:.3f}")
    picked = []
    for label, controls in (("independent", iid), ("persistent", sticky)):
        grid = [(c.probability, shares(c)) for c in controls]
        selected = choose(target, grid)
        control = next(c for c in controls if c.probability == selected)
        picked.append(selected)
        print(f"{label}: grid={grid}; frozen p={selected:.1f}; "
              f"training shares={shares(control)} placements={control.placements}")
    policies, t, mids = run(test, policies=[TrackedPolicy("inventory"), TrackedPolicy("inventory+flow"),
                                            TrackedBlind(picked[0]), PersistentBlind(picked[1], rho)],
                             quote_from=BEGIN)
    n = sum(ts >= BEGIN and typ == 4 for ts, typ, *_ in test)
    if not n:
        raise ValueError("zero visible holdout executions")
    print(f"Holdout: {n:,} displayed executions; 09:30:05–09:33 ET")
    target = shares(policies[1])
    for q in policies:
        m = metrics(q, t, mids, n)
        gap = m["shares"]/target-1 if target else float("nan")
        print(f'{q.name}: shares={m["shares"]} vs flow={gap:+.1%} placements={q.placements} '
              f'bad={m["rate"]:.1%} markout={m["markout"]:+.3f}c/share '
              f'markout/1k executions={1000*m["mark_per_event"]:+.2f}c '
              f'net_marked_pnl=${m["pnl"]:+.2f}')

        if decompose:
            print(f'  entry={m["entry"]:+.3f}c/share; mid move={m["mid_move"]:+.3f}c/share; '
                  f'covered={m["decomposed"]}/{m["scored"]} scored shares')


def main():
    p = ArgumentParser(description=__doc__)
    p.add_argument("training", type=str)
    p.add_argument("test", type=str)
    p.add_argument("--decompose", action="store_true", help="split markout into entry and mid movement")
    args = p.parse_args()
    if Path(args.training).samefile(args.test):
        p.error("training and test must be different sessions")
    try:
        train, test = tuple(rows(args.training)), tuple(rows(args.test))
        for day in (train, test):
            if not day or day[0][0] >= BEGIN or day[-1][0] < END-stamp("1"):
                raise ValueError("needs pre-open warm-up and a complete 09:30:05–09:33 ET window")
        experiment(train, test, decompose=args.decompose)
    except ValueError as err:
        p.error(str(err))


if __name__ == "__main__":
    main()
