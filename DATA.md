# Market data

Primary source: [LOBSTER sample directory](https://php.lobsterdata.com/info/DataSamples.php);
[message and snapshot field definitions](https://php.lobsterdata.com/info/DataStructure.php).
These are Nasdaq TotalView-ITCH-derived observations, not synthetic events.
The MIT license applies to the project code only, not third-party market data.

## LOBSTER replay

Files and SHA-256 used for the June 21, 2012 LOBSTER replay:

```
6562394b996138d5c4527b1282e77a1a385e844110550c34628fbd73bc5411e5  AAPL_2012-06-21_34200000_57600000_message_10.csv
ed75450031996e81bdc5fc985f6afe6851c81d7b2b39bccf13c56d845fe6ff5d  AAPL_2012-06-21_34200000_57600000_orderbook_10.csv
```

## Nasdaq opening-window checks

These use a second, independent data source: the public
[Nasdaq TotalView-ITCH 5.0 archive](https://emi.nasdaq.com/ITCH/Nasdaq%20ITCH/).
They do not use the LOBSTER ZIP or the two CSVs above.

| Raw gzip file | Role |
| --- | --- |
| `07302019.NASDAQ_ITCH50.gz` | July 30 calibration |
| `08302019.NASDAQ_ITCH50.gz` | August 30 holdout |
| `10302019.NASDAQ_ITCH50.gz` | October 30 holdout |
| `12302019.NASDAQ_ITCH50.gz` | December 30 holdout |

Compile and run the repository's `itch_extract.cpp` as shown in the
[opening-window instructions](README.md#two-date-opening-window-check).
For each file, extract from the start of the feed through 09:33 ET
(`34380` seconds) to reconstruct resting orders before quoting begins.
Do not start reading the raw stream at the first simulated quote.

The archive supports HTTP byte ranges. A compressed prefix can be used instead
of a full archive if the server returns HTTP 206 with the requested range and
the extractor exits successfully with coverage through 09:33 ET. A truncated
gzip stream alone does not establish coverage. If extraction fails or coverage
is short, fetch a larger prefix or the full file before running the replay.
Raw inputs and extracted event rows stay local.

The [Nasdaq ITCH specification, Order Executed With Price](https://www.nasdaqtrader.com/content/technicalsupport/specifications/dataproducts/NQTVITCHSpecification.pdf#page=14)
identifies non-printable `C` executions as transactions represented by a later
bulk print. The adapter maps `C/N` to a quantity-reduction row (type 2) at the
resting order's price, preserving queue depletion but excluding it from the
continuous-session execution count, simulated fills and signed flow. `C/Y`
remains type 4; its resting price is used for queue matching, not as a record
of the separately reported trade price. Invalid printable flags are rejected.
Previously extracted CSVs may not retain `C/N` information, so re-extract
from the original binary feeds. The README's historical Nasdaq tables remain
pinned to the previous extractor until the corrected four-date run is complete.

The two ITCH experiment commands reject identical parsed calibration and
holdout rows, including renamed or reformatted copies. The timestamps in these
CSV exports are intraday only: this check cannot establish distinct trading
dates for different-looking files. Keep the source archive names and use the
separate dates listed above.
