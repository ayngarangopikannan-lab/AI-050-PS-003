import unittest

from src.services.refund_service import RefundService


class TestRefundService(unittest.TestCase):

    def setUp(self):
        self.service = RefundService()

    def test_refund_48_hours_or_more(self):
        refund = self.service.calculate_refund(1000, 48, "CNF")
        self.assertEqual(refund, 750)

    def test_refund_12_to_48_hours(self):
        refund = self.service.calculate_refund(1000, 24, "CNF")
        self.assertEqual(refund, 500)

    def test_refund_4_to_12_hours(self):
        refund = self.service.calculate_refund(1000, 6, "CNF")
        self.assertEqual(refund, 250)

    def test_refund_below_4_hours(self):
        refund = self.service.calculate_refund(1000, 2, "CNF")
        self.assertEqual(refund, 0)

    def test_minimum_deduction(self):
        refund = self.service.calculate_refund(
            1000, 48, "CNF", minimum_deduction=100
        )
        self.assertEqual(refund, 650)


if __name__ == "__main__":
    unittest.main()