# Market data

Primary source: [LOBSTER sample directory](https://php.lobsterdata.com/info/DataSamples.php);
[message and snapshot field definitions](https://php.lobsterdata.com/info/DataStructure.php).
These are Nasdaq TotalView-ITCH-derived observations, not synthetic events.
The MIT license applies to the project code only, not third-party market data.

Files and SHA-256 used for the documented run:

```
6562394b996138d5c4527b1282e77a1a385e844110550c34628fbd73bc5411e5  AAPL_2012-06-21_34200000_57600000_message_10.csv
ed75450031996e81bdc5fc985f6afe6851c81d7b2b39bccf13c56d845fe6ff5d  AAPL_2012-06-21_34200000_57600000_orderbook_10.csv
```

Possible extension: [Nasdaq's raw TotalView-ITCH archive](https://emi.nasdaq.com/ITCH/Nasdaq%20ITCH/).
Those binary samples need a separate parser and were not used here.
