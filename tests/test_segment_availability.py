import unittest

from src.algorithms.segment_availability import (
    create_journey_mask,
    is_berth_available,
    occupy_berth,
    release_berth
)


class TestSegmentAvailability(unittest.TestCase):

    def test_non_overlapping_journeys(self):
        first = create_journey_mask(0, 3)
        second = create_journey_mask(3, 6)

        occupied = occupy_berth(0, first)

        self.assertTrue(is_berth_available(occupied, second))

    def test_overlapping_journeys(self):
        first = create_journey_mask(0, 4)
        second = create_journey_mask(2, 5)

        occupied = occupy_berth(0, first)

        self.assertFalse(is_berth_available(occupied, second))

    def test_release_berth(self):
        journey = create_journey_mask(0, 3)
        occupied = occupy_berth(0, journey)

        released = release_berth(occupied, journey)

        self.assertEqual(released, 0)


if __name__ == "__main__":
    unittest.main()