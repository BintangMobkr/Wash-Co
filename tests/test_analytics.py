import unittest
from datetime import date

from analytics import (
    build_monthly_analytics,
    customer_and_workload_insights,
    previous_months,
)


class AnalyticsTests(unittest.TestCase):
    def test_previous_months_crosses_year_boundary(self):
        self.assertEqual(
            previous_months(3, date(2026, 1, 15)),
            ["2025-11", "2025-12", "2026-01"],
        )

    def test_monthly_summary_excludes_cancelled_and_marks_missing_costs(self):
        rows = build_monthly_analytics(
            ["2026-06", "2026-07"],
            [
                {
                    "month": "2026-06",
                    "total": 100_000,
                    "paid": True,
                    "cancelled": False,
                },
                {
                    "month": "2026-06",
                    "total": 30_000,
                    "paid": True,
                    "cancelled": True,
                },
                {
                    "month": "2026-07",
                    "total": 45_000,
                    "paid": True,
                    "cancelled": False,
                },
            ],
            [{"period": "2026-06", "amount": 20_000}],
            [{"period": "2026-06", "revenue_target": 90_000, "profit_target": 60_000}],
        )
        self.assertEqual(rows.loc[0, "Jumlah pesanan"], 1)
        self.assertEqual(rows.loc[0, "Omzet lunas"], 100_000)
        self.assertEqual(rows.loc[0, "Laba setelah biaya tercatat"], 80_000)
        self.assertTrue(rows.loc[1, "Biaya tercatat"] != rows.loc[1, "Biaya tercatat"])
        self.assertTrue(
            rows.loc[1, "Laba setelah biaya tercatat"]
            != rows.loc[1, "Laba setelah biaya tercatat"]
        )

    def test_repeat_customer_and_busy_day_are_calculated_from_order_records(self):
        result = customer_and_workload_insights(
            [
                {
                    "customer_id": 1,
                    "cancelled": False,
                    "weekday": 0,
                },
                {
                    "customer_id": 1,
                    "cancelled": False,
                    "weekday": 0,
                },
                {
                    "customer_id": 2,
                    "cancelled": False,
                    "weekday": 2,
                },
                {
                    "customer_id": 3,
                    "cancelled": True,
                    "weekday": 0,
                },
            ]
        )
        self.assertEqual(result["repeat_rate"], 0.5)
        self.assertEqual(result["returning_customers"], 1)
        self.assertEqual(result["busiest_weekday"], "Senin")
        self.assertEqual(result["busiest_weekday_orders"], 2)


if __name__ == "__main__":
    unittest.main()
