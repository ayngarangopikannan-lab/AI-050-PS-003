import unittest

from src.services.fare_service import FareService


class TestFareService(unittest.TestCase):

    def setUp(self):
        self.service = FareService()

    def test_sleeper_fare(self):
        fare = self.service.calculate_fare(100, "SL")
        self.assertEqual(fare, 70.0)

    def test_ac_minimum_distance(self):
        fare = self.service.calculate_fare(100, "3A")
        self.assertEqual(fare, 357.0)

    def test_senior_concession(self):
        fare = self.service.calculate_fare(
            100, "SL", "SENIOR", 65
        )
        self.assertEqual(fare, 50.0)

    def test_tatkal_premium(self):
        fare = self.service.calculate_fare(
            100, "SL", "TATKAL"
        )
        self.assertEqual(fare, 85.0)

    def test_invalid_class(self):
        with self.assertRaises(ValueError):
            self.service.calculate_fare(100, "INVALID")


if __name__ == "__main__":
    unittest.main()