import argparse
import csv
import hashlib
import json
from dataclasses import asdict
from decimal import Decimal, InvalidOperation
from pathlib import Path

from .execution import Probe, compare, quantile, read_latency
from .replay import load_session, timestamp_ns


def summarize(probes: list[Probe]) -> dict:
    baseline = {p.decision_ns: p.cost for p in probes if p.policy == "fixed_median"}
    result = {}
    for policy in ("fixed_median", "empirical", "clipped_p99"):
        rows = [p for p in probes if p.policy == policy]
        totals = sorted(p.cost.total_usd for p in rows)
        pairs = [(p.cost, baseline[p.decision_ns]) for p in rows]
        priced = [(actual, ref) for actual, ref in pairs if actual.filled and ref.filled]
        deltas = [actual.total_usd - ref.total_usd for actual, ref in pairs]
        result[policy] = {
            "delay_p50_ns": quantile(sorted(p.latency_ns for p in rows), 50),
            "delay_p99_ns": quantile(sorted(p.latency_ns for p in rows), 99),
            "delay_max_ns": max(p.latency_ns for p in rows),
            "filled_shares": sum(p.cost.filled for p in rows),
            "requested_shares": sum(p.quantity for p in rows),
            "changed_fill_quantity_decisions": sum(a.filled != b.filled for a, b in pairs),
            "decisions_with_fills_in_both": len(priced),
            "changed_fill_price_decisions": sum(
                a.fill_notional_ticks * b.filled != b.fill_notional_ticks * a.filled
                for a, b in priced
            ),
            "mean_cost_usd": sum(totals) / len(rows),
            "p99_cost_usd": quantile(totals, 99),
            "mean_paired_delta_usd": sum(deltas) / len(rows),
            "min_paired_delta_usd": min(deltas),
            "max_paired_delta_usd": max(deltas),
            "higher_cost_decisions": sum(delta > 0 for delta in deltas),
            "lower_cost_decisions": sum(delta < 0 for delta in deltas),
        }
    return result


def _input_info(path: Path) -> dict[str, str]:
    with path.open("rb") as src:
        return {"name": path.name, "sha256": hashlib.file_digest(src, "sha256").hexdigest()}


def main() -> None:
    parser = argparse.ArgumentParser(description="Audit a LOBSTER tape and compare paired IOC execution costs")
    parser.add_argument("--messages", type=Path, required=True)
    parser.add_argument("--orderbook", type=Path, required=True)
    parser.add_argument("--latency", type=Path, required=True, help="CSV with sequence and wire_ns columns")
    parser.add_argument("--source", required=True, help="session description, including synthetic if generated")
    parser.add_argument("--latency-source", required=True, help="description of timing data provenance")
    parser.add_argument("--shares", type=int, default=100)
    parser.add_argument("--interval", default="1", help="seconds between decisions, default 1")
    parser.add_argument("--horizon", default="1", help="seconds to the opportunity-cost mark, default 1")
    parser.add_argument("--fee-bps", default="0.3", help="illustrative fee on executed notional")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--details", type=Path, help="optional new per-probe CSV; never overwrites a file")
    args = parser.parse_args()
    try:
        snapshots, audit = load_session(args.messages, args.orderbook)
        if audit.mismatched_rows:
            raise ValueError(f"{audit.mismatched_rows} book mismatches; {audit.first_mismatch}")
        latencies = read_latency(args.latency)
        interval, horizon, fees = timestamp_ns(args.interval), timestamp_ns(args.horizon), Decimal(args.fee_bps)
        probes, skipped = compare(
            snapshots, latencies, quantity=args.shares, interval_ns=interval, horizon_ns=horizon,
            fee_bps=fees, seed=args.seed,
        )
        if args.details:
            with args.details.open("x", newline="", encoding="utf-8") as target:
                writer = csv.writer(target)
                writer.writerow((
                    "decision_ns", "side", "policy", "latency_ns", "quantity", "filled", "fill_notional_ticks",
                    "spread_depth_usd", "delay_usd", "fees_usd", "opportunity_usd", "total_usd",
                ))
                for p in probes:
                    writer.writerow((
                        p.decision_ns, p.side, p.policy, p.latency_ns, p.quantity, p.cost.filled,
                        p.cost.fill_notional_ticks,
                        p.cost.spread_depth_usd, p.cost.delay_usd, p.cost.fees_usd,
                        p.cost.opportunity_usd, p.cost.total_usd,
                    ))
        summary = {
            "session": args.source, "latency_source": args.latency_source,
            "inputs": {key: _input_info(getattr(args, key)) for key in ("messages", "orderbook", "latency")},
            "config": {
                "shares": args.shares, "interval_ns": interval, "mark_horizon_ns": horizon,
                "fee_bps": fees, "seed": args.seed,
            },
            "book_audit": asdict(audit),
            "latency_samples": len(latencies),
            "paired_decisions": len(probes) // 3,
            "decisions_skipped_without_midpoint": skipped,
            "comparison": summarize(probes),
        }
        print(json.dumps(summary, indent=2, default=str))
    except (OSError, ValueError, InvalidOperation) as exc:
        parser.exit(2, f"quantforge: {exc}\n")


if __name__ == "__main__":
    main()
