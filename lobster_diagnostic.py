"""Descriptive, no-lookahead markout diagnostic on a LOBSTER archive."""
from argparse import ArgumentParser
from bisect import bisect_left
from collections import Counter
import csv
from io import TextIOWrapper
from statistics import mean
from zipfile import ZipFile

def load(path):
    with ZipFile(path) as z:
        msg,book=([n for n in z.namelist() if f'_{kind}_' in n and n.endswith('.csv')][0] for kind in ('message','orderbook'))
        with z.open(msg) as m,z.open(book) as b:
            rows=[]
            for x,y in zip(csv.reader(TextIOWrapper(m)),csv.reader(TextIOWrapper(b)),strict=True):
                if not x or not y: raise ValueError("Blank event or book row")
                t=float(x[0]); k=int(x[1]); px=int(x[4]); side=int(x[5])
                valid=int(y[1])>0 and int(y[3])>0 and 0<int(y[2])<=int(y[0])
                rows.append((t,k,px,side,(int(y[0])+int(y[2]))/2 if valid else None))
    if not rows or any(a[0]>b[0] for a,b in zip(rows,rows[1:])):
        raise ValueError("Empty file or events out of timestamp order")
    return rows

def buckets(rows,horizon):
    """Classify visible prints by prior aggressor EWMA, before observing each print."""
    times=[r[0] for r in rows]
    groups={k:[] for k in ('against flow','with flow','weak flow')}
    score=0.
    for i,(ts,kind,px,side,mid) in enumerate(rows):
        if kind!=4 or side not in (-1,1): continue
        j=bisect_left(times,ts+horizon,lo=i+1)-1 # public mid in force just before horizon
        if ts+horizon<=times[-1] and rows[j][4] is not None:
            future=rows[j][4]
            pre=rows[i-1][4] if i else None
            label='weak flow' if abs(score)<.25 else ('against flow' if side*score<0 else 'with flow')
            if pre is not None:
                groups[label].append((side*(future-px)/100, side*(future-pre)/100))
        score=.9*score+.1*(-side)
    return groups

if __name__=='__main__':
    ap=ArgumentParser();ap.add_argument('archive');a=ap.parse_args()
    rows=load(a.archive)
    print(f'{len(rows):,} aligned message/book rows. Event counts: {dict(sorted(Counter(r[1] for r in rows).items()))}')
    for h in (.1,1.,5.):
        print(f'\n{h:g}s visible executions; markout in cents/share')
        for k,x in buckets(rows,h).items():
            if x: print(f'{k:14} n={len(x):6,} under water={mean(y[0]<0 for y in x):6.1%}, fill-to-mid={mean(y[0] for y in x):+.4f}, mid-to-mid={mean(y[1] for y in x):+.4f}')
