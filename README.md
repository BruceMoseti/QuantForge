<div align="center">

# QuantForge

**A historical market replay lab that connects measured systems latency to the cost of executing an order.**

[Demo](#demo) · [Results](#results) · [Architecture](#architecture) · [Run it](#run-it) · [Research notes](docs/STUDY.md)

</div>

**Research question.** If the median delay stays almost the same but the tail gets much longer, do the same orders fill at meaningfully different prices?

QuantForge takes timings from the [C++ Trading Engine](https://github.com/BruceMoseti/C-Low-Latency-Trading-Systems-Engine) and applies them to identical orders on a **historical** book. Unlike the [LOB simulator](https://github.com/BruceMoseti/lob-simulator), it does not generate the market. Only the order's delay changes between runs.

![Applied p99 delay rose from 10.50 microseconds to 1.82 milliseconds; the cost changed for only six of 23,398 paired orders.](results/latency-and-cost.svg)

## Highlights

| Highlight | Evidence |
| --- | --- |
| **301,587 historical records replayed** | 290,254 visible-event delta checks and 11,332 unchanged-book checks passed. The first row seeds the book. |
| **23,398 paired order decisions** | Fixed median, draws from the measured trace, and the same draws clipped at the trace p99. All three arms use the same order times, sides, and sizes. |
| **Cost that reconciles** | Spread and displayed depth, midpoint movement before arrival, fees, and the cost of shares left unfilled are reported separately. |
| **Point-in-time firm features** | Later filings and corrections cannot leak into earlier decisions. The examples run without a download. |

## Demo

```console
$ make -s demo
```

In the [offline fixture](examples/demo_orderbook.csv), a 100-share sell is decided at 100 ms. The best bid stays at $100.00, but its displayed size drops from 400 to 50 shares **100 µs** after the decision.

| Applied delay | What the sell can take | Total cost vs. the decision midpoint |
| --- | --- | ---: |
| 50 µs (fixed) | 100 shares at $100.00 | $1.300000 |
| 150 µs (fixture draw) | 50 at $100.00 and 50 at $99.99 | $1.799985 |

The fill count and midpoint are unchanged. The cost difference is almost entirely from walking a second bid level, not from the market moving away. The historical study uses the same accounting.

## Results

**The delay tail got much longer. The order costs barely changed.** The replay uses the June 21, 2012 AAPL session from LOBSTER, with five displayed levels per side, 100-share probes once per second, and an illustrative 0.3 bps fee.

| Applied delay | Sample p99 | Maximum | Mean cost / order | Higher / lower cost vs. fixed |
| --- | ---: | ---: | ---: | ---: |
| Fixed at the trace median | 10.50 µs | 10.50 µs | $10.12004 | — |
| Draws from measured timings | 1.82 ms | 3.11 ms | $10.11983 | 2 / 4 |
| Same draws clipped at the trace p99 | 1.82 ms | 1.91 ms | $10.11983 | 2 / 4 |

Every arm filled **2,330,464 of 2,339,800 shares**. Clipping reduced the maximum applied delay, but it changed neither costs nor fills relative to the measured draws. For these probes, a larger latency number only mattered if it changed the executable book at arrival.

**Provenance.** The [timing trace](results/trading-engine-latency.csv.gz) contains 30,000 actual exchange-to-book timings from a separate run on an arm64 Linux VM, with synthetic traffic and 2% configured packet loss. It is a systems-delay input, not measured order-routing latency for AAPL. The [result JSON](results/aapl-study.json) contains the exact numbers, study settings, and input hashes.

## Architecture

```text
LOBSTER messages + books  ->  audit displayed liquidity -+
Trading Engine timings    ->  draw or cap applied delay -+
                                                        v
Same order at t  ->  book at t + delay  ->  fills and costs
```

| Decision | Why it matters |
| --- | --- |
| **Audit only what the feed shows.** | [`replay.py`](quantforge/replay.py) distinguishes zero displayed size inside the known book from unknown size beyond the last reported level. It does not invent orders to explain a level that moves into or out of view. |
| **Use exact timestamps and prices.** | Replay reads integer nanoseconds and price ticks. The last event at or before the requested time supplies the book; file order breaks timestamp ties. |
| **Separate spread from delay.** | [`execution.py`](quantforge/execution.py) charges crossing from the arrival midpoint and delay from decision midpoint to arrival midpoint. On filled shares they add to the difference from decision midpoint to fill price, so the spread is not charged twice. |
| **Treat each probe independently.** | A buy takes the cheapest displayed asks; a sell takes the highest bids. The book is not depleted for future probes. Unfilled shares are evaluated against a later mark, which is used for reporting, never for the order decision. |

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

Use `python3 -m quantforge --help` to run another session. `--details` writes one CSV row per probe and will not overwrite an existing file. See the [research notes](docs/STUDY.md) for the fill and cost equations and the original trace capture settings.

## What the replay cannot tell us

This is one session, with independent delay draws rather than the trace's original sequence. It is not a profit backtest: no passive queue position, hidden liquidity, interaction between probes, or market impact is modelled. Repeating the study across more sessions is the next test. A separate firm-level study still needs a historical universe, delisting returns, and verified feature availability timestamps.

**Sources:** [LOBSTER sample](https://php.lobsterdata.com/info/DataSamples.php) and [data format](https://php.lobsterdata.com/info/DataStructure.php) (market-data files not included); [pinned Trading Engine source](https://github.com/BruceMoseti/C-Low-Latency-Trading-Systems-Engine/tree/f09fe1bfd589a64ed502886e700c7ffb1ea7706c); [replay assumptions and limitations](https://hft.readthedocs.io/en/latest/order_fill.html).
