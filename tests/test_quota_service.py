import unittest

from src.models.passenger import Passenger
from src.services.quota_service import QuotaService


class TestQuotaService(unittest.TestCase):

    def setUp(self):
        self.service = QuotaService()

    def test_general_quota(self):
        passengers = [Passenger(1, "Arun", 25, "Male")]
        self.assertTrue(self.service.validate_quota(passengers, "GENERAL"))

    def test_ladies_quota_valid(self):
        passengers = [
            Passenger(1, "Priya", 22, "Female"),
            Passenger(2, "Anu", 25, "Female")
        ]
        self.assertTrue(self.service.validate_quota(passengers, "LADIES"))

    def test_ladies_quota_invalid(self):
        passengers = [
            Passenger(1, "Priya", 22, "Female"),
            Passenger(2, "Arun", 25, "Male")
        ]
        self.assertFalse(self.service.validate_quota(passengers, "LADIES"))

    def test_senior_quota_valid(self):
        passengers = [Passenger(1, "Ravi", 65, "Male")]
        self.assertTrue(self.service.validate_quota(passengers, "SENIOR"))

    def test_tatkal_quota(self):
        passengers = [Passenger(1, "Arun", 25, "Male")]
        self.assertTrue(self.service.validate_quota(passengers, "TATKAL"))


if __name__ == "__main__":
    unittest.main()