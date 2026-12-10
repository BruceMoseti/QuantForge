"""Plot the empirical delay survival function from the bundled capture."""

import math
from collections import Counter
from pathlib import Path

from quantforge.execution import quantile, read_latency

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    delays = sorted(read_latency(ROOT / "results/latency-trace.csv.gz"))
    total = len(delays)
    x_low = math.floor(math.log10(delays[0]))
    x_high = math.ceil(math.log10(delays[-1]))
    y_low = math.floor(-math.log10(total))
    left, right, top, bottom = 98, 715, 98, 336

    def x_for(ns: float) -> float:
        return left + (math.log10(ns) - x_low) / (x_high - x_low) * (right - left)

    def y_for(fraction: float) -> float:
        return top + math.log10(fraction) / y_low * (bottom - top)

    grid = []
    for power in range(x_low, x_high + 1):
        x = x_for(10**power)
        grid.append(f'<path d="M{x:.2f} {top}V{bottom}" class="grid"/>'
                    f'<text x="{x:.2f}" y="360" text-anchor="middle">{10**(power - 3):,}</text>')
    for power in range(0, y_low - 1, -1):
        y = y_for(10**power)
        grid.append(f'<path d="M{left} {y:.2f}H{right}" class="grid"/>'
                    f'<text x="85" y="{y + 5:.2f}" text-anchor="end">{10**(power + 2):g}%</text>')
    path = [f"M{left} {top}"]
    remaining = total
    for delay, count in Counter(delays).items():
        path.append(f"H{x_for(delay):.2f}")
        remaining -= count
        # A logarithmic axis ends at the last positive exceedance fraction.
        if remaining:
            path.append(f"V{y_for(remaining / total):.2f}")
    median, p99 = quantile(delays, 50), quantile(delays, 99)
    markers = [
        f'<path d="M{x_for(ns):.2f} {top}V{bottom}" class="guide"/>'
        for ns in (median, p99)
    ]
    print(f"""<svg xmlns="http://www.w3.org/2000/svg" width="760" height="412" viewBox="0 0 760 412"
 role="img" aria-labelledby="title desc">
  <title id="title">Empirical latency exceedance</title>
  <desc id="desc">A log-log plot of the share of {total:,} measured delays above each threshold.
  The median is {median / 1_000:.2f} microseconds and the p99 is {p99 / 1_000:.1f} microseconds.</desc>
  <style>
    text {{font: 15px "DejaVu Sans", sans-serif; fill: #24313b}}
    .title {{font-size: 23px; font-weight: 700}}
    .grid {{stroke: #dce3e8}}
    .guide {{stroke: #697e8c; stroke-dasharray: 4 4}}
  </style>
  <rect width="760" height="412" fill="white"/>
  <text x="26" y="33" class="title">Empirical latency exceedance</text>
  <text x="26" y="61">{total:,} measurements from synthetic exchange traffic</text>
  <text x="26" y="83">Dashed lines: trace median {median / 1_000:.2f} &#181;s; p99 {p99 / 1_000:,.1f} &#181;s</text>
  {''.join(grid)}
  {''.join(markers)}
  <path d="M{left} {top}V{bottom}H{right}" fill="none" stroke="#40545f"/>
  <path d="{' '.join(path)}" fill="none" stroke="#126351" stroke-width="2"/>
  <text x="407" y="391" text-anchor="middle">Delay threshold (&#181;s, log scale)</text>
  <text x="24" y="217" text-anchor="middle" transform="rotate(-90 24 217)">Share of samples above threshold</text>
</svg>""")


if __name__ == "__main__":
    main()
