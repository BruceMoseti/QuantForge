<div align="center">

# QuantForge

**Replay a historical order book to measure how arrival delay changes simulated fills and execution costs.**

[Study](#aapl-replay-study) · [Demo](#demo) · [Architecture](#architecture) · [Run it](#run-it) · [Research notes](docs/STUDY.md)

</div>

**Research question.** If the median delay stays almost the same but the slowest orders arrive much later, how often do the same orders fill at a different price or in a different quantity? How much does that change their cost?

QuantForge replays the same hypothetical order at different arrival times. It keeps the decision time, side, size, and recorded market events unchanged, then looks up the displayed book at each simulated arrival. The order takes the available liquidity; any remaining shares are cancelled.

## AAPL Replay Study

The replay uses the June 21, 2012 AAPL session: five displayed levels per side and alternating 100-share buys and sells once per second. A separate latency capture supplies the delays. The comparison uses a fixed median, draws from that capture, and the same draws capped at the capture's 99th percentile. The fee is an illustrative 0.3 basis points.

| Applied delay | Median | p99 | Orders with a different fill price | Mean cost / order |
| --- | ---: | ---: | ---: | ---: |
| Fixed at the trace median | 10.50 µs | 10.50 µs | Baseline | $10.12004 |
| Draws from the capture | 10.54 µs | 1.82 ms | 6 | $10.11983 |
| Same draws capped at trace p99 | 10.54 µs | 1.82 ms | 6 | $10.11983 |

**Six fill prices changed out of 23,398 decisions.** No order changed its executed quantity; every arm filled 2,330,464 of 2,339,800 shares. For the six affected orders, costs ranged from $3.30 lower to $0.96 higher than with fixed delay. Capping the tail cut the maximum delay from 3.11 ms to 1.91 ms without changing fills or costs. In this session, a much higher p99 had almost no effect on average cost.

![Empirical exceedance curve for 30,000 captured delays. Median: 10.50 microseconds; p99: 1,913.4 microseconds.](results/latency-and-cost.svg)

The curve shows the **input capture**, not the resampled delays in the table. The vertical axis gives the share of samples exceeding each delay threshold. The trace measures exchange-to-book delay on **synthetic traffic**; it does not measure order-routing latency for AAPL. See the [bundled trace](results/latency-trace.csv.gz) and the [full replay results with input hashes](results/aapl-study.json).

## Demo

```sh
make -s demo
```

The [offline demo](examples/demo_orderbook.csv) shows why a fill price can change even when the best bid and midpoint do not. A 100-share sell is submitted at 100 ms. The displayed size at $100.00 drops from 400 shares to 50 before the slower order arrives.

| Applied delay | What the sell can take | Total cost vs. the decision midpoint |
| --- | --- | ---: |
| 50 µs (fixed) | 100 shares at $100.00 | $1.300000 |
| 150 µs (fixture draw) | 50 at $100.00 and 50 at $99.99 | $1.799985 |

Both orders fill the full 100 shares. The second order costs nearly $0.50 more because it uses a second bid level, not because the midpoint moved.

## Architecture

```text
Messages + snapshots -> verify displayed book
Order time + delay   -> look up book at arrival
Arrival book + order -> filled shares, average price, and cost
```

| Decision | Why it matters |
| --- | --- |
| **Audit only what the feed shows.** | [`replay.py`](quantforge/replay.py) distinguishes zero displayed size inside the known book from unknown size beyond the last reported level. It checked 301,586 book transitions in this session without a mismatch. |
| **Use exact timestamps and prices.** | Replay reads integer nanoseconds and price ticks. The last event at or before the requested time supplies the book; file order breaks timestamp ties. |
| **Separate spread from delay.** | [`execution.py`](quantforge/execution.py) charges crossing from the arrival midpoint and delay from decision midpoint to arrival midpoint. On filled shares they add to the difference from decision midpoint to fill price, so the spread is not charged twice. |
| **Compare price and quantity separately.** | [`__main__.py`](quantforge/__main__.py) compares volume-weighted prices only when both arms execute shares. It counts quantity changes separately, so identical total volume cannot hide differences on individual orders. |

## Firm-level inputs

[`panel.py`](quantforge/panel.py) joins a feature to a stable firm ID and decision timestamp. A release available after that timestamp cannot be used, even if its accounting period has already ended. A restatement only updates the feature from the moment the restatement became available.

`make panel-demo` shows the decision before a filing, the first decision after it, and a later correction. This is a clean input boundary, not a completed asset-pricing study.

## Run it

Python 3.11+ and `make`; no Python packages to install.

```sh
make test
make demo
make panel-demo
make data                    # fetch the pinned public LOBSTER sample
make -s study | cmp - results/aapl-study.json
make -s figure | cmp - results/latency-and-cost.svg
```

Use `python3 -m quantforge --help` to run another session. `--details` writes one CSV row per probe, including exact filled notional in integer price units. See the [research notes](docs/STUDY.md) for the cost equations and the capture settings.

## What the replay cannot tell us

This is one session, with independent delay draws rather than the trace's original sequence. It is not a profit backtest: no passive queue position, hidden liquidity, interaction between probes, or market impact is modelled. Repeating the study across more sessions is the next test. A separate firm-level study still needs a historical universe, delisting returns, and verified feature availability timestamps.

**Market data:** [LOBSTER sample](https://php.lobsterdata.com/info/DataSamples.php) and [file format](https://php.lobsterdata.com/info/DataStructure.php). The market-data files are downloaded directly, not included in this repository.
