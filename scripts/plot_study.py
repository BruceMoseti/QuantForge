"""Draw the README figure from results/aapl-study.json, without plot packages."""

import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    study = json.loads((ROOT / "results/aapl-study.json").read_text())
    rows = study["comparison"]
    measured = rows["empirical"]
    higher, lower = measured["higher_cost_decisions"], measured["lower_cost_decisions"]
    decisions = study["paired_decisions"]
    # Place delay on a log scale: a linear axis would hide the fixed baseline.
    ticks = [10 ** power for power in range(
        math.floor(math.log10(min(row["delay_p99_ns"] for row in rows.values()))),
        math.ceil(math.log10(max(row["delay_max_ns"] for row in rows.values()))) + 1,
    )]
    start, span = math.log10(ticks[0]), math.log10(ticks[-1] / ticks[0])

    def x_for(ns: int) -> float:
        return 70 + (math.log10(ns) - start) / span * 474

    marks = []
    for ns in ticks:
        x = x_for(ns)
        label = f"{ns / 1_000:g} \u00b5s" if ns < 1_000_000 else f"{ns / 1_000_000:g} ms"
        marks.append(f'<path d="M{x:.2f} 181 V351" stroke="#cbd5d0"/>'
                     f'<text x="{x:.2f}" y="378" text-anchor="middle" class="small">{label}</text>')
    for y, key, label in (
        (210, "fixed_median", "Fixed at measured median"),
        (273, "empirical", "Draws from measured trace"),
        (336, "clipped_p99", "Same draws, clipped"),
    ):
        p99 = x_for(rows[key]["delay_p99_ns"])
        maximum = x_for(rows[key]["delay_max_ns"])
        marks.append(f'<text x="70" y="{y - 14}" class="label">{label}</text>'
                     f'<path d="M70 {y} H544" stroke="#cbd5d0"/>'
                     f'<path d="M{p99:.2f} {y} H{maximum:.2f}" stroke="#526462" stroke-dasharray="4 3"/>'
                     f'<path d="M{maximum:.2f} {y - 7} v14" stroke="#172d2d" stroke-width="1.5"/>'
                     f'<circle cx="{p99:.2f}" cy="{y}" r="5" fill="#126858"/>')
    svg_marks = "\n".join(marks)
    print(f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 920 458" width="920" height="458" role="img"
 aria-labelledby="title desc">
  <title id="title">A longer tail, nearly the same order costs</title>
  <desc id="desc">Delay grew from a fixed median of {rows['fixed_median']['delay_p99_ns'] / 1000:.2f} microseconds
  to a sample p99 of {measured['delay_p99_ns'] / 1_000_000:.2f} milliseconds. Only {higher + lower} of
  {decisions:,} paired decisions had different costs on this historical session.</desc>
  <style>
    text {{font-family: "Avenir Next", "Segoe UI", sans-serif; fill:#172d2d}}
    .mono {{font-family: Menlo, Consolas, monospace; letter-spacing:1px; font-size:12px}}
    .label {{font-size:15px; font-weight:600}}
    .small {{font-size:13px; fill:#485e5a}}
    .on-dark {{fill:#edf6f0}}
  </style>
  <rect width="920" height="458" rx="22" fill="#edf3ed"/>
  <path d="M0 22Q0 0 22 0h876q22 0 22 22v2H0z" fill="#126858"/>
  <text x="36" y="54" class="mono">QUANTFORGE / EXECUTION STUDY 01</text>
  <text x="36" y="96" font-size="35" font-weight="700">A longer tail. Nearly the same cost.</text>
  <text x="36" y="124" class="small">AAPL replay, June 21, 2012 / Same decisions and book in all three arms</text>
  <text x="36" y="161" class="mono">APPLIED DELAY / LOG SCALE</text>
  {svg_marks}
  <circle cx="70" cy="405" r="4.5" fill="#126858"/><text x="83" y="410" class="small">p99</text>
  <path d="M130 398v13" stroke="#172d2d" stroke-width="1.5"/>
  <text x="141" y="410" class="small">max</text>
  <rect x="603" y="146" width="281" height="265" rx="15" fill="#172d2d"/>
  <text x="625" y="178" class="mono on-dark">ORDERS WITH A CHANGED COST</text>
  <text x="625" y="251" class="on-dark" font-size="65" font-weight="700">{higher + lower}</text>
  <text x="710" y="247" class="on-dark" font-size="20">of {decisions:,}</text>
  <path d="M625 269H862" stroke="#638078"/>
  <text x="625" y="303" class="label on-dark">{higher} higher</text>
  <text x="754" y="303" class="label on-dark">{lower} lower</text>
  <text x="625" y="350" class="small on-dark">Measured draws vs. fixed delay.</text>
  <text x="625" y="374" class="small on-dark">Same total shares filled.</text>
  <text x="36" y="436" class="small">Historical displayed book + timing trace from synthetic packets in a Linux VM. Not a profit test.</text>
</svg>""")


if __name__ == "__main__":
    main()
