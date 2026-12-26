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

## Two-date opening-window check

**Reproduction note (December 26, 2026).** The Nasdaq tables below and their
saved outputs are historical results from the
[pre-correction extractor](https://github.com/liufucheng860-hash/market-maker-replay/tree/6fd60e11e4dbd9ca8f29b7c482e619b7f9180cec).
That version treated every `C` (execution with price) message as a continuous
execution, including non-printable events later represented in a bulk trade.
The current extractor keeps their displayed-book reductions but excludes
non-printable events from simulated fills and signed flow. Its synthetic
regression tests pass; the four historical archives have not yet been
re-extracted with the correction, so the effect on the reported numbers is
unverified. Re-extract all four dates before interpreting a new comparison;
use the pinned revision only to reproduce the original tables. The LOBSTER
and synthetic results above use separate inputs and are not affected by this
adapter change.

This is a short cross-date robustness check, not a full-session replication.
We reconstructed AAPL from the public Nasdaq TotalView-ITCH 5.0 sample on
July 30, 2019 and froze the blind widening control before testing December 30,
2019. Both windows are 09:30:05–09:33 ET. The replay reconstructs resting orders
from the start of the feed; simulated quoting only starts at 09:30:05.
The cutoff was chosen for common file coverage, before evaluating the strategies.

| Dec 30 holdout | Shares | Negative 1 s markout | Mean 1 s markout/share |
| --- | ---: | ---: | ---: |
| Inventory only | 501 | 68.1% | −2.470¢ |
| Inventory + flow | 430 | 62.8% | −2.012¢ |
| Inventory + blind widening | 331 | 72.8% | −2.002¢ |

The calibration matched 337 flow shares to 330 blind shares. On the holdout,
the blind control filled **23% fewer shares** than flow, and mean markouts
were almost identical. Flow had a lower bad-fill fraction than inventory
alone, the reverse of the original LOBSTER day, but this is not an
equal-participation comparison. The test covers one short holdout window;
the independent blind draws also do not match quote lifetimes.

To reproduce, download the two named gzip samples from the
[Nasdaq archive](https://emi.nasdaq.com/ITCH/Nasdaq%20ITCH/). The first
192 MiB of each compressed file were sufficient for this specific cutoff.
The extractor must exit successfully and report coverage through 09:33 ET
for each run. It reads binary input, handles adds, reductions, visible
executions, replacements and stock trading status, and fails on unknown
resting orders. Hidden and cross prints are not displayed fill opportunities.
No Nasdaq input files or derived event rows are distributed with this repo.

```sh
g++ -std=c++17 -O3 itch_extract.cpp -o /tmp/itch_extract
mkdir -p local-data
gzip -dc /path/to/07302019.NASDAQ_ITCH50.gz | /tmp/itch_extract 34380 > local-data/jul.csv
gzip -dc /path/to/12302019.NASDAQ_ITCH50.gz | /tmp/itch_extract 34380 > local-data/dec.csv
python itch_open_check.py local-data/jul.csv local-data/dec.csv
```

The extractor stops reading when it reaches the cutoff, so gzip upstream can
report a broken pipe on a full file. Check the extractor's exit status and
coverage line. See [the output](itch_open_result.txt).

## Persistent flow-blind control

The original two-date test above is unchanged. This extension isolates one
difference in the control: independent draws can cause unnecessarily frequent
cancel/replaces. The persistent policy retains its previous widening state
with probability `rho`; otherwise it redraws flat, bid-widened or ask-widened.
We estimate `rho` from adjacent valid **training** signal states after removing
the agreement expected from independent draws, then choose the widening
probability by minimizing the training share gap. Both parameters and the
random seed are fixed on the holdout. Neither blind policy reads holdout flow.

| Dec 30 holdout | Shares | Quote insertions¹ | Negative 1 s markout | Mean 1 s markout/share |
| --- | ---: | ---: | ---: | ---: |
| Inventory only | 501 | 785 | 68.1% | −2.470¢ |
| Inventory + flow | 430 | 783 | 62.8% | −2.012¢ |
| Independent blind | 331 | 1,738 | 72.8% | −2.002¢ |
| Persistent blind | 380 | 826 | 68.4% | −1.789¢ |

¹ Accepted simulated order insertions, including replacements; maintaining an
order at the same price does not count. This is a churn proxy, not a full
quote-lifetime distribution.

On training, flow filled 337 shares and the persistent control filled 338
(frozen `rho=0.939`, `p=0.8`). On holdout, persistence brought both order
insertions and participation closer to flow, but still filled **11.6% fewer**
shares. Flow had fewer negative markouts as a fraction of filled shares, but
its mean signed markout was worse. This one short holdout with one fixed seed
does not establish an equal-participation effect or a trading edge.

Run against the same two opening-window exports:

```sh
python itch_persistent_check.py local-data/jul.csv local-data/dec.csv
python -m unittest discover -v
```

See [the full output](itch_persistent_result.txt), including markout per
1,000 displayed execution messages.

### Three opening-window holdouts

We kept the July 30, 2019 calibration, fixed seed and frozen control settings
unchanged and ran the same AAPL replay on two additional dates from the
[Nasdaq archive](https://emi.nasdaq.com/ITCH/Nasdaq%20ITCH/). No holdout was
used to tune the controls. All three quote windows are 09:30:05–09:33 ET.

| 2019 holdout | Shares, flow / persistent blind | Negative 1s markouts, flow / blind | Mean signed 1s markout, flow / blind (¢/share) |
|---|---:|---:|---:|
| Aug 30 | 211 / 249 | 61.6% / 40.2% | −1.770 / −0.263 |
| Oct 30 | 226 / 255 | 40.7% / 32.5% | +0.409 / +1.320 |
| Dec 30 | 430 / 380 | 62.8% / 68.4% | −2.012 / −1.789 |

The persistent control had a better mean signed markout on each of these
three windows. The negative-markout fraction changed direction across dates,
and the persistent control still filled between 11.6% fewer and 18.0% more
shares than flow. This is a comparison of the implemented policies, not an
estimate at equal participation or a test of full-session profitability.

To reproduce the two added dates, extract the official
`08302019.NASDAQ_ITCH50.gz` and `10302019.NASDAQ_ITCH50.gz` files using the
same cutoff above (34380 seconds ET), then run:

```sh
python itch_persistent_check.py local-data/jul.csv local-data/aug.csv
python itch_persistent_check.py local-data/jul.csv local-data/oct.csv
```

### Entry versus subsequent price movement

Add `--decompose` to the persistent-control command to split signed 1-second
markout into fill price versus the pre-fill mid, and subsequent movement in
that mid. Both parts are share-weighted on fills with both midpoints; the
command reports coverage against the original scored shares. The horizon
mid is the last observation strictly before the 1-second boundary.

| 2019 holdout | Entry: flow / persistent blind (¢/share) | Mid movement: flow / persistent blind (¢/share) |
|---|---:|---:|
| Aug 30 | +1.424 / +1.624 | −3.194 / −1.888 |
| Oct 30 | +2.135 / +2.355 | −1.726 / −1.035 |
| Dec 30 | +1.698 / +1.645 | −3.709 / −3.434 |

Coverage was complete for both policies in all three windows. The markout
gap mainly came from subsequent mid movement, not from different entry
prices. December even showed slightly better entries for flow. The policies
still filled different shares, so this is not a causal or equal-participation
comparison.
