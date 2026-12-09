import unittest

from src.models.rac_allocation import RACAllocation
from src.services.rac_service import RACService


class TestRACService(unittest.TestCase):

    def setUp(self):
        self.service = RACService(rac_limit=2)

    def test_add_rac_passenger(self):
        allocation = RACAllocation(
            1, 101, "B001", 5, "Station A", "Station D"
        )

        self.service.add_passenger(allocation)

        self.assertEqual(len(self.service.get_rac_list()), 1)

    def test_rac_capacity_limit(self):
        allocation1 = RACAllocation(
            1, 101, "B001", 5, "Station A", "Station D"
        )
        allocation2 = RACAllocation(
            2, 102, "B002", 5, "Station A", "Station D"
        )
        allocation3 = RACAllocation(
            3, 103, "B003", 5, "Station A", "Station D"
        )

        self.service.add_passenger(allocation1)
        self.service.add_passenger(allocation2)

        with self.assertRaises(ValueError):
            self.service.add_passenger(allocation3)

    def test_remove_rac_passenger(self):
        allocation = RACAllocation(
            1, 101, "B001", 5, "Station A", "Station D"
        )

        self.service.add_passenger(allocation)
        removed = self.service.remove_passenger(101)

        self.assertEqual(removed.passenger_id, 101)
        self.assertEqual(len(self.service.get_rac_list()), 0)


if __name__ == "__main__":
    unittest.main()