"""Synthetic, paired market-making pilot. Python 3 stdlib only."""
from dataclasses import dataclass
from math import exp, sqrt, tanh
from random import Random
from statistics import mean, stdev

H, CAP, FEE = 8, 12, .08
POLICIES = ("fixed", "inventory", "inventory+flow")

@dataclass(frozen=True)
class Event:
    mid: int
    sign: int
    qty: int

def replay(seed, stressed, n=3600):
    rng, z, fair = Random(seed), 0., 10_000.
    rho = exp(-.10)
    out = []
    for t in range(n):
        regime = 1.25 if stressed and ((t // 450) % 3 == 1) else 0.
        z = regime + rho*(z-regime) + sqrt(1-rho*rho)*rng.gauss(0,1)
        sign = 1 if rng.random() < .5+(.33*tanh(z) if stressed else 0.) else -1
        out.append(Event(round(fair), sign, min(28,1+int(rng.expovariate(.115)))))
        fair += (.89*z if stressed else 0.) + .82*rng.gauss(0,1)
    return out

def quotes(inv, flow, policy):
    # Quote distances in whole ticks from the currently visible mid.
    skew = round(inv/3) if policy != "fixed" else 0
    signal = round(3*flow) if policy == "inventory+flow" else 0
    # Shift both quotes in the predicted direction; never cross the public mid.
    return max(1,2+skew-signal), max(1,2-skew+signal)

def order_fills(qty, distance):
    # At touch (distance 1) there are 3 lots ahead; each deeper level
    # adds 5 lots of synthetic background depth before our quote.
    return qty > 3+5*(distance-1)

def run(events, policy):
    cash=0.; inv=0; flow=0.; risk=[]; fills=[]; submitted=0
    for t,e in enumerate(events[:-H]):
        bid,ask=quotes(inv,flow,policy)  # before observing this event's market order
        side=-e.sign
        enabled=abs(inv+side)<=CAP
        submitted+=enabled
        dist=bid if side==1 else ask
        if enabled and order_fills(e.qty,dist):
            price=e.mid-side*dist
            cash-=side*price+FEE; inv+=side
            fills.append((t,side,price))
        risk.append(abs(inv)); flow=.84*flow+.16*e.sign
    marks=[side*(events[t+H].mid-price) for t,side,price in fills]
    return dict(pnl=cash+inv*events[-H].mid, fills=len(fills), fill_rate=len(fills)/(submitted or 1),
                abs_inv=mean(risk), markout=mean(marks) if marks else 0.,
                bad_count=sum(x<0 for x in marks), bad_rate=sum(x<0 for x in marks)/(len(marks) or 1),
                cap=max(risk))

if __name__=="__main__":
    for stress in (False,True):
        tapes=[replay(s,stress) for s in range(40)]
        grouped={p:[run(t,p) for t in tapes] for p in POLICIES}
        print("PERSISTENT FLOW" if stress else "NEUTRAL FLOW")
        print("policy                 P&L     fills   fill%  abs.inv   markout     bad#   bad%")
        for p,rows in grouped.items():
            m=lambda key:mean(r[key] for r in rows)
            print(f"{p:19} {m('pnl'):8.1f} {m('fills'):8.1f} {m('fill_rate'):7.1%} {m('abs_inv'):8.2f} {m('markout'):9.3f} {m('bad_count'):8.1f} {m('bad_rate'):7.1%}")
        a,b=(grouped[p] for p in POLICIES[1:])
        d=[y['pnl']-x['pnl'] for x,y in zip(a,b)]
        print(f"Paired flow-vs-inventory P&L: {mean(d):.1f} +/- {1.96*stdev(d)/sqrt(len(d)):.1f} (approx. 95% MC interval)\n")
