# Market-maker replay

**Does stepping back from one side of the book avoid adverse fills, or just lose executions?**

An event-driven, passive quoting experiment on 400,391 Nasdaq order-book events:
AAPL, June 21, 2012, ten visible levels. Three policies see identical messages.
The strongest-looking synthetic policy does not survive this historical check.

| Policy · 1 ms quote delay | Shares filled | Peak absolute inventory | Negative 1 s markout | Net marked P&L |
| --- | ---: | ---: | ---: | ---: |
| Fixed at best bid/ask | 3,882 | 100 | 33.7% | $76.24 |
| Inventory-aware | 3,550 | 68 | 33.1% | $89.88 |
| Inventory + order flow | 2,525 | 65 | 38.2% | −$27.64 |

The flow rule cut filled shares **29%**, but the share-weighted bad-fill rate rose
**5.1 percentage points**. At 5 ms, its P&L beat the inventory baseline even as
its markout worsened; at 10 ms, both comparisons favored inventory-only. Those
are sensitivity checks on the same day, not independent replications. See
[all outputs](replay_result.txt).

## Run it

Python 3.10+, standard library only. Download **Apple → level 10** from the
[LOBSTER sample directory](https://php.lobsterdata.com/info/DataSamples.php).
Keep that ZIP local; no historical data is bundled. The replay used the
corresponding AAPL archive from a public mirror after the official endpoint was
unavailable. The two CSVs used in this run are listed in [DATA.md](DATA.md).

```sh
python -m unittest -v
python replay.py /path/to/LOBSTER_SampleFile_AAPL_2012-06-21_10.zip
python replay.py /path/to/LOBSTER_SampleFile_AAPL_2012-06-21_10.zip --latency-ms 5
python pilot.py
```

## How fills work

Each decision uses data through the current message. A replacement quote becomes
eligible after the modeled delay. Unchanged quotes keep their place. At activation,
displayed volume at the price is ahead of us; known order IDs and remaining
anonymous depth are tracked separately. Later arrivals do not join ahead.
Cancellations advance the queue but never fill us. Visible executions at the
same price can partially fill an order only after the queue ahead has been
accounted for. The replay does not let the simulated orders change the recorded
book. It drops orders when the observed book crosses them rather than claiming
a synthetic taking fill.

All policies use 10-share orders and a ±100-share cap. The inventory policy
widens the inventory-increasing side one tick beyond ±30 shares, inclusive.
The flow policy also widens the exposed side one tick on a large EWMA of
previously observed signed visible trades (alpha 0.1; threshold 0.25). The
widening rules do not stack. Cash includes an assumed $0.003/share fee. Ending
inventory is marked to the final valid mid, not liquidated. One-second markout
uses the last mid strictly before the horizon and is used only for evaluation;
the output reports both fill-to-mid and pre-fill-mid-to-future-mid.

This is an estimate of historical queue opportunities, not an exchange replay:
LOBSTER starts with anonymous depth and censors events outside the reported
levels; neither hidden order priority, trade-through fills, response to our
orders, nor venue routing is modeled. One historical session cannot establish
live profitability or isolate the causal effect at comparable fill rates.

## Controlled check

`pilot.py` runs 40 paired synthetic seeds per regime. An Ornstein–Uhlenbeck
process models latent order-flow pressure, not mean reversion in the stock
price. The persistent-pressure generator gives flow predictive power by
construction. The neutral control does not. Flow tilt reduced bad fills in the
persistent generator but not in the real-data replay. See [synthetic results](synthetic_result.txt).
The separate `lobster_diagnostic.py` measures realized historical print
markouts without pretending those fills belonged to our strategies.

Next validation: use additional sessions and compare against a no-signal
widening policy calibrated to a similar participation rate on a separate period.

## Does trading less explain the result?

Run `python participation.py /path/to/LOBSTER_SampleFile_AAPL_2012-06-21_10.zip`.
We pick a flow-blind widening probability using trades before 11:00 ET only.
The control starts from the inventory policy and sometimes backs one randomly
selected side off by a tick; it never reads signed flow. The best candidate
on the fixed grid fills 1,003 shares versus 948 for inventory + flow in
calibration. For the holdout, all strategies start flat at 11:00:05 ET, with
the historical book and flow score warmed up from prior events. No parameter
is selected from the holdout.

| Same-day holdout | Shares | Negative 1 s markout | Mean 1 s markout/share |
| --- | ---: | ---: | ---: |
| Inventory only | 2,457 | 33.9% | +0.808¢ |
| Inventory + flow | 1,575 | 38.2% | +0.632¢ |
| Inventory + blind widening | 2,175 | 36.7% | +0.696¢ |

The volume match **did not carry into the holdout**: the blind policy
filled 38% more shares than the flow policy. It is a calibration-matched
control, not a same-volume result. The flow policy had fewer adverse shares
per 1,000 market execution messages (33.2 vs. 44.1), but worse markout per
filled share and less positive signed markout per execution message.
See [the full output](participation_result.txt). The comparison does not
identify a causal improvement or replace testing on independent trading days.
