import unittest
from decimal import Decimal
from pathlib import Path

from quantforge.__main__ import summarize
from quantforge.execution import compare, estimate_cost, read_latency
from quantforge.replay import Book, Snapshot, load_session


class ExecutionTests(unittest.TestCase):
    def test_partial_fill_cost_components_reconcile_exactly(self):
        book = Book(((1_000_000, 100),), ((1_020_000, 2), (1_050_000, 3)))
        arrival = Snapshot(5, book, True)
        result = estimate_cost(arrival, 1, 8, 2_000_000, 2_040_000, Decimal(1))
        self.assertEqual(result.filled, 5)
        self.assertEqual(result.spread_depth_usd, Decimal(14))
        self.assertEqual(result.delay_usd, Decimal(5))
        self.assertEqual(result.fees_usd, Decimal("0.0519"))
        self.assertEqual(result.opportunity_usd, Decimal(6))
        self.assertEqual(result.total_usd, Decimal("25.0519"))

    def test_sells_take_highest_bid_and_improving_delay_is_negative(self):
        book = Book(((1_020_000, 5), (1_000_000, 100)), ((1_040_000, 100),))
        result = estimate_cost(Snapshot(5, book, True), -1, 4, 2_000_000, 2_000_000, Decimal(0))
        self.assertEqual(result.filled, 4)
        self.assertEqual(result.spread_depth_usd, Decimal(4))
        self.assertEqual(result.delay_usd, Decimal(-12))
        self.assertEqual(result.total_usd, Decimal(-8))

    def test_arrival_uses_last_snapshot_at_tied_timestamp_not_next_quote(self):
        def quote(at, ask, trading=True):
            return Snapshot(at, Book(((10_000, 99),), ((ask, 1),)), trading)

        rows = [quote(0, 12_000), quote(2, 13_000), quote(2, 14_000), quote(3, 18_000),
                quote(5, 19_000, trading=False), quote(10, 11_000)]
        options = {"quantity": 2, "interval_ns": 4, "horizon_ns": 5, "fee_bps": Decimal(0), "seed": 77}
        first = compare(rows, [2], **options)
        self.assertEqual(first, compare(rows, [2], **options))
        probes, skipped = first
        self.assertEqual(skipped, 0)
        self.assertEqual(len(probes), 6)
        self.assertEqual([p.cost.filled for p in probes], [1, 1, 1, 0, 0, 0])
        self.assertEqual(probes[0].cost.spread_depth_usd, Decimal("0.2"))
        self.assertEqual(probes[0].cost.opportunity_usd, Decimal("0.3"))
        self.assertEqual(probes[3].side, -1)

    def test_tail_clip_uses_same_draw_and_preserves_median_for_fixed_arm(self):
        quote = Book(((10_000, 99),), ((12_000, 99),))
        delay = [1] * 99 + [100]
        probes, _ = compare(
            [Snapshot(0, quote, True), Snapshot(2_000, quote, True)], delay,
            quantity=1, interval_ns=5, horizon_ns=101, fee_bps=Decimal(0), seed=42,
        )
        empirical = [p.latency_ns for p in probes if p.policy == "empirical"]
        clipped = [p.latency_ns for p in probes if p.policy == "clipped_p99"]
        self.assertIn(100, empirical)
        self.assertEqual(clipped, [min(sample, 1) for sample in empirical])
        self.assertTrue(all(p.latency_ns == 1 for p in probes if p.policy == "fixed_median"))

    def test_same_share_count_can_hide_a_change_in_execution_price(self):
        examples = Path(__file__).resolve().parents[1] / "examples"
        rows, _ = load_session(examples / "demo_message.csv", examples / "demo_orderbook.csv")
        probes, _ = compare(
            rows, read_latency(examples / "demo_latency.csv"), quantity=100, interval_ns=100_000_000,
            horizon_ns=50_000_000, fee_bps=Decimal("0.3"), seed=1,
        )
        measured = summarize(probes)["empirical"]
        self.assertEqual(measured["changed_fill_quantity_decisions"], 0)
        self.assertEqual(measured["changed_fill_price_decisions"], 1)
        self.assertEqual(measured["max_paired_delta_usd"], Decimal("0.499985"))
