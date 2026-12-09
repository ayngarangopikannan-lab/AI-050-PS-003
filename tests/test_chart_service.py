import unittest
from datetime import datetime, timedelta

from src.services.chart_service import ChartService


class TestChartService(unittest.TestCase):

    def setUp(self):
        self.service = ChartService()

    def test_prepare_chart_after_deadline(self):
        departure = datetime.now() + timedelta(hours=3)

        chart = self.service.prepare_chart(
            "T001", departure, []
        )

        self.assertTrue(chart.is_finalized)
        self.assertEqual(chart.train_id, "T001")

    def test_prepare_chart_before_deadline(self):
        departure = datetime.now() + timedelta(hours=6)

        with self.assertRaises(ValueError):
            self.service.prepare_chart(
                "T001", departure, []
            )


if __name__ == "__main__":
    unittest.main()