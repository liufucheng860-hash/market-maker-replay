"""Passive market-making overlay on LOBSTER historical order events."""
from argparse import ArgumentParser
from bisect import bisect_left
from dataclasses import dataclass, field
import csv
from io import TextIOWrapper
from zipfile import ZipFile

UNIT = 10_000
TICK = 100  # AAPL: one cent
LOT = 10
CAP = 100
PERIOD = 50_000_000
LATENCY = 1_000_000
FEE = .003  # assumed USD/share, not a historical fee schedule
HORIZON = 1_000_000_000

@dataclass(slots=True)
class Quote:
    price: int
    left: int
    ahead: dict
    anonymous: int
    total: int = field(init=False)

    def __post_init__(self):
        self.total = sum(self.ahead.values()) + self.anonymous

    def event(self, typ, oid, qty, known):
        """Only executions can fill; cancellations may advance the queue."""
        if typ not in (2, 3, 4):
            return 0
        was_ahead = self.total
        if oid in self.ahead:
            used = min(qty, self.ahead[oid])
            self.ahead[oid] -= used
            if not self.ahead[oid]:
                del self.ahead[oid]
            self.total -= used
        elif not known:
            used = min(qty, self.anonymous)
            self.anonymous -= used
            self.total -= used
        # A named historical order added after us is a fill opportunity
        # only once the historical volume ahead has been accounted for.
        if typ != 4 or self.total:
            return 0
        fill = min(self.left, max(0, qty - was_ahead))
        self.left -= fill
        return fill

def stamp(s):
    whole, _, ns = s.partition('.')
    return int(whole)*1_000_000_000 + int(ns.ljust(9,'0'))

def read_rows(path):
    with ZipFile(path) as z:
        m,b = ([n for n in z.namelist() if f'_{k}_' in n and n.endswith('.csv')][0]
               for k in ('message','orderbook'))
        with z.open(m) as mfile,z.open(b) as bfile:
            for x,y in zip(csv.reader(TextIOWrapper(mfile)),csv.reader(TextIOWrapper(bfile)),strict=True):
                levels = tuple(map(int,y))
                yield stamp(x[0]), *map(int,x[1:]), levels

class Book:
    def __init__(self):
        self.by_price = {}
        self.ids = {}

    def apply(self, typ, oid, qty, px, side):
        if typ == 1:
            self.by_price.setdefault((side,px), {})[oid] = qty
            self.ids[oid] = (side,px)
        elif typ in (2,3,4) and oid in self.ids:
            key = self.ids[oid]
            level = self.by_price[key]
            level[oid] -= qty
            if typ == 3 or level[oid] <= 0:
                del level[oid]
                del self.ids[oid]
                if not level:
                    del self.by_price[key]

def snapshot(levels):
    if not levels or not (0 < levels[2] < levels[0] and levels[1]>0 and levels[3]>0):
        return None
    return {side:{levels[i+p]: levels[i+p+1] for i in range(0,len(levels),4)
                  if levels[i+p+1]>0} for side,p in ((-1,0),(1,2))}

class Policy:
    def __init__(self,name,latency=LATENCY):
        self.name = name
        self.latency = latency
        self.pos = 0
        self.cash = 0.
        self.fills = []
        self.peak = 0
        self.quotes = {}
        self.pending = None
        self.next = 0

    def arrive(self, ts, levels, book):
        if self.pending is None or self.pending[0] > ts:
            return
        _, desired = self.pending
        self.pending = None
        if levels is None:
            self.quotes.clear()
            return
        bb,ba = max(levels[1]),min(levels[-1])
        for s in (1,-1):
            p = desired.get(s)
            if p is None or (p>=ba if s==1 else p<=bb) or s*self.pos+LOT>CAP:
                self.quotes.pop(s,None)
            elif s not in self.quotes or self.quotes[s].price != p:
                known = dict(book.by_price.get((s,p),{}))
                shown = levels[s].get(p)
                # Outside the published depth, the queue is not observable.
                if shown is None and ((p<min(levels[s])) if s==1 else (p>max(levels[s]))):
                    self.quotes.pop(s,None)
                    continue
                anonymous = max(0,(shown or 0)-sum(known.values()))
                self.quotes[s] = Quote(p,LOT,known,anonymous)

    def decide(self, ts, levels, flow):
        if ts < self.next:
            return
        self.next = ts+PERIOD
        q = {}
        if levels is not None:
            bb,ba = max(levels[1]),min(levels[-1])
            for s,bbo in ((1,bb),(-1,ba)):
                if s*self.pos+LOT>CAP:
                    continue
                away = self.name!='fixed' and s*self.pos>=30
                # With an upward flow score, move the exposed ask back,
                # and vice versa. Groups/threshold fixed before replay.
                away |= self.name=='inventory+flow' and s*flow<-.25
                q[s] = bbo-s*TICK*bool(away)
        self.pending = ts+self.latency,q

    def execution(self, ts, typ, oid, qty, px, s, known, pre_mid):
        if s not in self.quotes or self.quotes[s].price != px:
            return
        q = self.quotes[s]
        n = q.event(typ,oid,qty,known)
        if n:
            assert typ == 4 and abs(self.pos+s*n) <= CAP
            self.pos += s*n
            self.peak = max(self.peak,abs(self.pos))
            self.cash -= s*n*px/UNIT + n*FEE
            self.fills.append((ts,s,n,px,pre_mid))
            if not q.left:
                del self.quotes[s]

def run(rows,latency=LATENCY,*,policies=None,quote_from=0):
    if policies is None:
        policies = [Policy(n,latency) for n in ('fixed','inventory','inventory+flow')]
    times,mids = [],[]
    book,levels,flow = Book(),None,0.
    prev_mid = None
    halted = False
    # Quote only the continuous regular session; first event initializes public state.
    for ts,typ,oid,qty,px,s,post in rows:
        if times and ts<times[-1]:
            raise ValueError('out-of-sequence rows')
        levels_new = snapshot(post)
        post_mid = (post[0]+post[2])/2 if levels_new else None
        if typ == 7:
            halted = px != 1
        if halted or typ in (6,7):
            for policy in policies:
                policy.quotes.clear()
                policy.pending = None
        else:
            for policy in policies:
                policy.arrive(ts,levels,book)
                policy.execution(ts,typ,oid,qty,px,s,oid in book.ids,prev_mid)
                # Inventory cap is checked against resting orders too.
                for side in tuple(policy.quotes):
                    q = policy.quotes[side]
                    if side*policy.pos+q.left>CAP or levels_new is None or (
                        q.price>=post[0] if side==1 else q.price<=post[2]):
                        del policy.quotes[side]
        book.apply(typ,oid,qty,px,s)
        if typ==4 and s in (-1,1):
            flow=.9*flow-.1*s
        if ts >= quote_from and not halted and typ not in (6,7):
            for policy in policies:
                policy.decide(ts,levels_new,flow)
        times.append(ts)
        mids.append(post_mid)
        levels,prev_mid = levels_new,post_mid
    if not times:
        raise ValueError('empty data')
    return policies,times,mids

def summarize(p,times,mids):
    shares=sum(x[2] for x in p.fills)
    final=next(x for x in reversed(mids) if x is not None)/UNIT
    good=[]
    for ts,s,n,px,pre in p.fills:
        j=bisect_left(times,ts+HORIZON)-1
        if ts+HORIZON<=times[-1] and mids[j] is not None and pre is not None:
            good.append((n,s*(mids[j]-px)/100,s*(mids[j]-pre)/100))
    n=sum(x[0] for x in good)
    mid=lambda k: sum(x[0]*x[k] for x in good)/n if n else float('nan')
    bad=sum(x[0] for x in good if x[1]<0)/n if n else float('nan')
    return (f'{p.name:15} fills {len(p.fills):4,} shares {shares:5,} peak {p.peak:3} '
            f'end {p.pos:+4} net MTM ${p.cash+p.pos*final:+8.2f} 1s bad {bad:6.1%} '
            f'fill→mid {mid(1):+.3f}¢ mid→mid {mid(2):+.3f}¢')

if __name__=='__main__':
    ap=ArgumentParser(description=__doc__)
    ap.add_argument('archive',help='Local LOBSTER AAPL 10-level sample archive')
    ap.add_argument('--latency-ms',type=float,default=1.)
    args=ap.parse_args()
    if not 0 < args.latency_ms <= PERIOD/1e6:
        ap.error('latency must be > 0 and at most the decision interval (50 ms)')
    p,t,m=run(read_rows(args.archive),round(args.latency_ms*1e6))
    print(f'{len(t):,} AAPL Nasdaq events | 10-share orders | ±{CAP} share cap | 50 ms decisions | {args.latency_ms:g} ms delay')
    for policy in p:
        print(summarize(policy,t,m))
