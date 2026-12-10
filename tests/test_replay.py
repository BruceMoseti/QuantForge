import csv
import tempfile
import unittest
from pathlib import Path

from quantforge.execution import read_latency
from quantforge.replay import load_session, timestamp_ns

EXAMPLES = Path(__file__).parents[1] / "examples"


class ReplayTests(unittest.TestCase):
    def test_exact_nanoseconds_and_no_silent_rounding(self):
        self.assertEqual(timestamp_ns("34200.00426064"), 34_200_004_260_640)
        for invalid in ("34200.000000000004", "34200.0000000001", "-1", "86400", "1e-5", "1."):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                timestamp_ns(invalid)

    def test_message_timestamps_normalize_near_nanosecond_export_noise(self):
        with tempfile.TemporaryDirectory() as tmp:
            messages, book = Path(tmp) / "messages.csv", Path(tmp) / "book.csv"
            messages.write_text("1.123456789004,1,1,10,100,1\n2.999999999996,5,2,2,115,-1\n")
            book.write_text("120,10,100,10\n" * 2)
            tape, audit = load_session(messages, book)
        self.assertEqual([row.time_ns for row in tape], [1_123_456_789, 3_000_000_000])
        self.assertEqual(audit.normalized_timestamp_rows, 2)
        self.assertEqual(audit.mismatched_rows, 0)

    def test_message_timestamp_rejects_sub_nanosecond_precision_beyond_tolerance(self):
        with tempfile.TemporaryDirectory() as tmp:
            messages, book = Path(tmp) / "messages.csv", Path(tmp) / "book.csv"
            messages.write_text("1.123456789125,1,1,10,100,1\n")
            book.write_text("120,10,100,10\n")
            with self.assertRaisesRegex(ValueError, "within 0.01 ns"):
                load_session(messages, book)

    def test_realistic_truncated_levels_do_not_imply_missing_size(self):
        tape, audit = load_session(EXAMPLES / "demo_message.csv", EXAMPLES / "demo_orderbook.csv")
        self.assertEqual((audit.rows, audit.mismatched_rows), (8, 0))
        self.assertEqual(audit.visible_delta_checks, 5)
        self.assertEqual(audit.event_price_outside_depth, 1)
        self.assertEqual(tape[4].book.bids, ((999_900, 90), (999_800, 90)))

    def test_different_row_counts_cannot_be_silently_zipped(self):
        with tempfile.TemporaryDirectory() as tmp:
            book = Path(tmp) / "book.csv"
            book.write_text("1000200,80,999900,90\n")
            with self.assertRaisesRegex(ValueError, "different row counts"):
                load_session(EXAMPLES / "demo_message.csv", book)

    def test_corrupt_comparable_level_is_caught(self):
        with tempfile.TemporaryDirectory() as tmp:
            book = Path(tmp) / "book.csv"
            with (EXAMPLES / "demo_orderbook.csv").open() as src:
                rows = list(csv.reader(src))
            rows[1][3] = "399"
            with book.open("w", newline="") as dst:
                csv.writer(dst).writerows(rows)
            _, audit = load_session(EXAMPLES / "demo_message.csv", book)
            self.assertGreater(audit.mismatched_rows, 0)
            self.assertIn("expected +400, got +399", audit.first_mismatch)

    def test_quotes_only_during_halt_are_not_tradable(self):
        with tempfile.TemporaryDirectory() as tmp:
            messages, book = Path(tmp) / "messages.csv", Path(tmp) / "book.csv"
            messages.write_text("1,1,1,10,100,1\n2,7,0,0,-1,-1\n3,7,0,0,0,-1\n4,7,0,0,1,-1\n")
            book.write_text("120,10,100,10\n" * 4)
            tape, audit = load_session(messages, book)
        self.assertEqual([s.mid_twice for s in tape], [220, None, None, 220])
        self.assertEqual(audit.mismatched_rows, 0)

    def test_latency_loader_rejects_missing_sequence(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "latency.csv"
            path.write_text("sequence,wire_ns\n1001,55\n1003,90\n")
            with self.assertRaisesRegex(ValueError, "sequence gap"):
                read_latency(path)
