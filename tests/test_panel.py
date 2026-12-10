import unittest
from datetime import date, datetime
from decimal import Decimal

from quantforge.panel import Release, point_in_time


class PanelTests(unittest.TestCase):
    def test_only_available_vintages_and_newest_observed_period_are_used(self):
        def release(day, period, value, firm="issuer-1"):
            return Release(firm, "value", date.fromisoformat(period), datetime.fromisoformat(day), Decimal(value))

        old = release("2025-01-10T12:00Z", "2024-09-30", "5")
        new = release("2025-02-15T12:00Z", "2024-12-31", "6")
        restated = release("2025-03-03T10:00Z", "2024-12-31", "8")
        old_restatement = release("2025-02-24T12:00Z", "2024-09-30", "99")
        other_firm = release("2025-01-10T12:00Z", "2024-09-30", "24", "issuer-2")
        decisions = [
            ("issuer-1", datetime.fromisoformat(value)) for value in (
                "2025-01-07T12:00Z", "2025-02-15T11:59Z", "2025-02-15T12:00Z",
                "2025-02-28T12:00Z", "2025-03-03T11:00Z",
            )
        ]
        output = list(point_in_time([restated, other_firm, old, old_restatement, new], decisions))
        self.assertEqual(output, list(zip(
            [value for _, value in decisions[1:]], [old, new, new, restated], strict=True
        )))

    def test_ambiguous_releases_fail_instead_of_using_input_file_order(self):
        timestamp = datetime.fromisoformat("2025-01-10T12:00Z")
        prefix = ("issuer", "feature", date.fromisoformat("2024-12-31"), timestamp)
        with self.assertRaisesRegex(ValueError, "ambiguous duplicate release"):
            list(point_in_time([Release(*prefix, Decimal(1)), Release(*prefix, Decimal(2))],
                               [("issuer", timestamp)]))
