"""Paired, price-taking IOC probes on a fixed historical tape."""

import csv
import gzip
import random
from bisect import bisect_right
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

from .replay import Snapshot

TICKS_PER_DOLLAR = 10_000
BPS_PER_UNIT = 10_000


@dataclass(frozen=True, slots=True)
class Cost:
    filled: int
    fill_notional_ticks: int
    spread_depth_usd: Decimal
    delay_usd: Decimal
    fees_usd: Decimal
    opportunity_usd: Decimal

    @property
    def total_usd(self) -> Decimal:
        return self.spread_depth_usd + self.delay_usd + self.fees_usd + self.opportunity_usd


@dataclass(frozen=True, slots=True)
class Probe:
    decision_ns: int
    side: int
    policy: str
    latency_ns: int
    quantity: int
    cost: Cost


def estimate_cost(
    arrival: Snapshot, side: int, quantity: int, decision_mid: int, mark_mid: int, bps: Decimal
) -> Cost:
    arrival_mid = arrival.mid_twice
    remaining, notional = quantity, 0
    if arrival_mid is not None:
        levels = arrival.book.asks if side == 1 else arrival.book.bids
        for price, available in levels:
            filled_here = min(remaining, available)
            notional += filled_here * price
            remaining -= filled_here
            if not remaining:
                break
    filled = quantity - remaining
    mid = arrival_mid if arrival_mid is not None else decision_mid
    units = 2 * TICKS_PER_DOLLAR
    return Cost(
        filled,
        notional,
        Decimal(side * (2 * notional - filled * mid)) / units,
        Decimal(side * filled * (mid - decision_mid)) / units,
        Decimal(notional) * bps / (TICKS_PER_DOLLAR * BPS_PER_UNIT),
        Decimal(side * remaining * (mark_mid - decision_mid)) / units,
    )


def read_latency(path: Path) -> list[int]:
    """Read consecutive delay samples in nanoseconds from a CSV."""
    open_csv = gzip.open if path.suffix == ".gz" else open
    with open_csv(path, mode="rt", newline="", encoding="utf-8") as source:
        reader = csv.DictReader(source)
        if not {"sequence", "wire_ns"}.issubset(reader.fieldnames or ()):
            raise ValueError("latency CSV needs sequence and wire_ns columns")
        delays = []
        previous = None
        for row in reader:
            try:
                seq, latency = int(row["sequence"]), int(row["wire_ns"])
                if latency < 0 or (previous is not None and seq != previous + 1):
                    raise ValueError
            except (TypeError, ValueError) as exc:
                raise ValueError(f"bad latency sample or sequence gap at row {reader.line_num}") from exc
            delays.append(latency)
            previous = seq
    if not delays:
        raise ValueError("latency trace is empty")
    return delays


def quantile(ordered, percentile: int):
    """Nearest-rank percentile of a sorted nonempty sequence."""
    return ordered[(len(ordered) * percentile + 99) // 100 - 1]


def compare(
    snapshots: list[Snapshot], latencies: list[int], *, quantity: int,
    interval_ns: int, horizon_ns: int, fee_bps: Decimal, seed: int
) -> tuple[list[Probe], int]:
    if quantity < 1 or interval_ns < 1 or not fee_bps.is_finite() or fee_bps < 0:
        raise ValueError("use positive quantity and interval and a finite, non-negative fee")
    ordered = sorted(latencies)
    if not ordered or ordered[0] < 0 or horizon_ns <= ordered[-1]:
        raise ValueError("mark horizon must exceed all delays, which must be non-negative")
    median, p99 = quantile(ordered, 50), quantile(ordered, 99)
    times = [row.time_ns for row in snapshots]
    mids = [row.mid_twice for row in snapshots]
    mark_times, valid_mids = [], []
    for time, mid in zip(times, mids, strict=True):
        if mid is not None:
            mark_times.append(time)
            valid_mids.append(mid)
    first_grid_time = ((times[0] + interval_ns - 1) // interval_ns) * interval_ns
    rng = random.Random(seed)
    probes: list[Probe] = []
    skipped = 0
    for tick, decision in enumerate(range(first_grid_time, times[-1] - horizon_ns + 1, interval_ns)):
        entry_mid = mids[bisect_right(times, decision) - 1]
        sample = rng.choice(latencies)
        if entry_mid is None:
            skipped += 1
            continue
        mark_mid = valid_mids[bisect_right(mark_times, decision + horizon_ns) - 1]
        side = 1 if tick % 2 == 0 else -1
        for policy, delay in (
            ("fixed_median", median), ("empirical", sample), ("clipped_p99", min(sample, p99))
        ):
            arrival = snapshots[bisect_right(times, decision + delay) - 1]
            cost = estimate_cost(arrival, side, quantity, entry_mid, mark_mid, fee_bps)
            probes.append(Probe(decision, side, policy, delay, quantity, cost))
    if not probes:
        raise ValueError("no usable probe decisions; check the session, interval, and horizon")
    return probes, skipped
