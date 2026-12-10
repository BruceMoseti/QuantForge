# Research note: when does the latency tail matter?

## Comparison

The original study uses the reported depth-five NASDAQ book for AAPL on June 21, 2012. The extension runs all five full-session, depth-five books from the same public sample without changing the protocol. At each whole second we alternate buy and sell, request 100 shares, and try to fill once using only displayed opposite-side liquidity. This is a diagnostic probe, not a signal. Each virtual order is independent; it does not alter the tape. If the visible book has insufficient size, the rest remains unfilled.

The three delay arms are a constant trace median, seeded draws with replacement from the full timing trace, and those same draws with values beyond the trace p99 clipped. The seed is 42 for each book, with a one-second opportunity mark and an illustrative fee of 0.3 basis points. This keeps decisions paired and changes only delay. Clipping is a counterfactual, not a measurement of an upgraded network. Independent draws also drop any serial correlation from the original timing sequence. The cross-stock totals are descriptive; the books are not independent trading dates.

## Book checks

Each message is paired with its post-event snapshot. A visible event must change size by the reported amount at the event's price when that price is observable both before and after the event. Other comparable levels must not change. A padded side establishes zero size at missing levels; a truncated side does not. Hidden trades and halt messages must leave the displayed book unchanged. Cross trades and the initial row are counted but not delta-checked. Use `--messages` and `--orderbook` from the same symbol, date and depth. A failed check stops the study.

The method checks aggregate displayed size, not order IDs, FIFO priority, or levels that were never shown. The last snapshot at or before a time supplies the book. When several events share a timestamp, the last one in file order wins. Dollar costs use decimal arithmetic and price ticks are integers.

LOBSTER specifies timestamps to nanosecond precision, but three sample files contain a few values like `43002.632812672004`. Only message timestamps with extra digits within 0.01 ns of the nearest whole nanosecond are normalized. All other sub-nanosecond values are rejected. The audit counts normalized rows (eight across the five books); CLI intervals and horizons still require exact nanoseconds.

## Cost accounting

Let `s` be +1 for buys or -1 for sells, `m0` the midpoint at decision, `ma` the midpoint at arrival, `p` the weighted average fill price, `q` the filled shares, `u` the unfilled shares, and `mh` the latest usable midpoint at the one-second mark.

| Component | Formula | Interpretation |
| --- | --- | --- |
| Spread and visible depth | `s × q × (p − ma)` | Crossing the spread and walking displayed levels |
| Delay | `s × q × (ma − m0)` | The midpoint moving before the order arrived |
| Fees | `q × p × fee rate` | A fee on filled notional only |
| Opportunity | `s × u × (mh − m0)` | The cost of the unfilled quantity relative to the decision price |

The first two terms add to `s × q × (p − m0)`, so spread is not charged again as slippage. Costs can be negative when prices move in favor of the order. If trading is halted or the quote is unusable at arrival, there is no fill; the opportunity mark uses the last valid midpoint at or before the mark. There is no endogenous market impact or hidden liquidity in this model.

For each decision, subtract the fixed-delay cost from the alternative's cost. Report the signed difference, any change in executed quantity, and any change in volume-weighted fill price. The price comparison includes only orders that execute shares in both arms. Rather than round prices before comparing, cross-multiply the integer notional and share count: `N1 / q1` differs from `N0 / q0` exactly when `N1 × q0` differs from `N0 × q1`.

## Reproduction

```sh
make data
make -s study | cmp - results/aapl-study.json
make -s figure | cmp - results/latency-and-cost.svg
make data-all
make -s study-all | cmp - results/five-stock-study.json
```

The [bundled input](../results/latency-trace.csv.gz) contains 30,000 consecutive exchange-to-book samples. The source and consumer were in the same Ubuntu 26.04 arm64 VM on an Apple Silicon host. The feed offered 50,000 synthetic messages per second with a configured packet loss rate of 2%; 592 messages were recovered over TCP. There was no CPU pinning.

The CSV columns are `sequence`, `recovered` and `wire_ns`. Only message order and delay are needed for the replay. The chart shows the raw capture's empirical exceedance function, `count(delay > threshold) / count(all samples)`, with log-scaled axes; it stops before the exceedance reaches zero. The original timings are fixed input for reproduction and are not synchronized with the historical book. Do not redistribute the market data without the provider's permission.

## Next study

Repeat the experiment across licensed sessions on different trading dates. Before inspecting those sessions, set the decision rule, size, fee assumptions and primary cost metric. Compare against a queue-position model separately from marketable probes. Add confidence intervals across independent dates, not by treating orders or books from one date as independent. For the firm-level track, use the point-in-time join with a vetted historical universe, delisting returns and a holdout that is isolated from tuning.
