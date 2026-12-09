import unittest

from src.models.berth import Berth
from src.models.coach import Coach
from src.services.berth_allocation_service import BerthAllocationService


class TestBerthAllocationService(unittest.TestCase):

    def setUp(self):
        self.service = BerthAllocationService()

        self.coach = Coach(
            "S1",
            "SL",
            [
                Berth(1, "S1", "LOWER"),
                Berth(2, "S1", "UPPER"),
                Berth(3, "S1", "MIDDLE")
            ]
        )

    def test_allocate_available_berth(self):
        berth = self.service.allocate_berth(
            [self.coach], 0, 3
        )
        self.assertIsNotNone(berth)

    def test_allocate_preferred_berth(self):
        berth = self.service.allocate_berth(
            [self.coach], 0, 3, "UPPER"
        )
        self.assertEqual(berth.berth_type, "UPPER")

    def test_no_berth_for_overlapping_journey(self):
        self.service.allocate_berth([self.coach], 0, 3)

        # Only one berth is made available for this test.
        single_berth_coach = Coach(
            "S2", "SL", [Berth(4, "S2", "LOWER")]
        )

        first = self.service.allocate_berth(
            [single_berth_coach], 0, 3
        )
        second = self.service.allocate_berth(
            [single_berth_coach], 1, 4
        )

        self.assertIsNotNone(first)
        self.assertIsNone(second)


if __name__ == "__main__":
    unittest.main()