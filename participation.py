"""Calibrate a flow-blind widening control on an early block; score on later events."""
from argparse import ArgumentParser
from bisect import bisect_left
from random import Random
from replay import (
    CAP, HORIZON, LATENCY, LOT, PERIOD, TICK, UNIT, Policy, read_rows, run, stamp,
)

class BlindWiden(Policy):
    """Widen one randomly chosen side, with a fixed, calibrated probability."""
    def __init__(self, probability, seed=23):
        super().__init__('blind widening', LATENCY)
        self.rng = Random(seed)
        self.probability = probability

    def decide(self, ts, levels, flow):
        if ts < self.next:
            return
        self.next = ts + PERIOD
        q = {}
        if levels is not None:
            widened = self.rng.choice((-1, 1)) if self.rng.random() < self.probability else 0
            for side, best in ((1, max(levels[1])), (-1, min(levels[-1]))):
                if side * self.pos + LOT <= CAP:
                    away = side * self.pos >= 30 or side == widened
                    q[side] = best - side * TICK * away
        self.pending = ts + self.latency, q

def shares(policy):
    return sum(n for _, _, n, _, _ in policy.fills)

def calibrate(rows, candidates):
    flow = Policy('inventory+flow')
    controls = [BlindWiden(p) for p in candidates]
    run(rows, policies=[flow, *controls])
    target = shares(flow)
    if not target:
        raise ValueError('No calibration fills; participation cannot be matched.')
    return target, [(c.probability, shares(c)) for c in controls]

def choose(target, grid):
    return min(grid, key=lambda pair: (abs(pair[1] - target), pair[0]))[0]

def metrics(p, times, mids, opportunities):
    marked, adverse, scored = 0., 0, 0
    entry, movement, decomposed = 0., 0., 0
    for ts, side, n, px, pre_mid in p.fills:
        j = bisect_left(times, ts + HORIZON) - 1
        if ts + HORIZON <= times[-1] and j >= 0 and mids[j] is not None:
            mark = side * (mids[j] - px) / 100
            marked += n * mark
            scored += n
            adverse += n * (mark < 0)
            if pre_mid is not None:
                entry += n * side * (pre_mid - px) / 100
                movement += n * side * (mids[j] - pre_mid) / 100
                decomposed += n
    final_mid = next(m for m in reversed(mids) if m is not None)
    return dict(shares=shares(p), scored=scored, adverse=adverse,
                decomposed=decomposed,
                entry=entry/decomposed if decomposed else float('nan'),
                mid_move=movement/decomposed if decomposed else float('nan'),
                rate=adverse/scored if scored else float('nan'),
                markout=marked/scored if scored else float('nan'),
                mark_per_event=marked/opportunities, peak=p.peak, end=p.pos,
                pnl=p.cash + p.pos * final_mid / UNIT)

def main():
    ap = ArgumentParser(description=__doc__)
    ap.add_argument('archive', help='Local LOBSTER AAPL 10-level sample archive')
    cfg = ap.parse_args()
    rows = list(read_rows(cfg.archive))
    cal_end, held_start = stamp('39600'), stamp('39605')  # 11:00 ET + five-second gap
    k = bisect_left([row[0] for row in rows], cal_end)
    if not k or rows[-1][0] <= held_start:
        ap.error('expected a Nasdaq session spanning both sides of 11:00 ET')
    grid = tuple(i / 10 for i in range(11))
    target, evaluated = calibrate(rows[:k], grid)
    chosen = choose(target, evaluated)
    policies = [Policy('inventory'), Policy('inventory+flow'), BlindWiden(chosen)]
    # Warm the historical book and flow state without taking or carrying positions.
    p, times, mids = run(rows, policies=policies, quote_from=held_start)
    n = sum(r[0] >= held_start and r[1] == 4 for r in rows)
    if not n:
        ap.error('no visible executions in the holdout')
    print('AAPL 2012-06-21 sample | calibration before 11:00 ET | holdout from 11:00:05 ET')
    print('The blind rule never reads flow; its one-side widening is seeded (23).')
    print(f'Calibration flow shares: {target:,}; candidate p:shares = ' +
          ' '.join(f'{p:.1f}:{c}' for p,c in evaluated))
    print(f'Frozen blind widening p={chosen:.1f}; holdout visible execution events={n:,}.')
    for strategy in p:
        m = metrics(strategy, times, mids, n)
        print(f'{strategy.name:16} shares={m["shares"]:5,d} scored={m["scored"]:5,d} '
              f'bad={m["rate"]:6.1%} markout={m["markout"]:+.3f}c/share '
              f'bad/1k events={1000*m["adverse"]/n:5.1f} shares '
              f'mark/event={m["mark_per_event"]:+.3f}c peak={m["peak"]:3d} '
              f'end={m["end"]:+4d} net MTM={m["pnl"]:+.2f} USD')

if __name__ == '__main__':
    main()
