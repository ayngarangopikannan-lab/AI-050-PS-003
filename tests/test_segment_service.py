import unittest

from src.models.berth import Berth
from src.services.segment_service import SegmentService


class TestSegmentService(unittest.TestCase):

    def setUp(self):
        self.service = SegmentService()
        self.berth = Berth(1, "S1", "LOWER")

    def test_check_availability(self):
        self.assertTrue(
            self.service.check_availability(self.berth, 0, 3)
        )

    def test_reserve_berth(self):
        self.service.reserve_berth(self.berth, 0, 3)

        self.assertFalse(
            self.service.check_availability(self.berth, 0, 3)
        )

    def test_free_berth(self):
        self.service.reserve_berth(self.berth, 0, 3)
        self.service.free_berth(self.berth, 0, 3)

        self.assertTrue(
            self.service.check_availability(self.berth, 0, 3)
        )


if __name__ == "__main__":
    unittest.main()