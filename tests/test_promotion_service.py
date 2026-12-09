import unittest

from src.models.passenger import Passenger
from src.models.passenger_reservation import PassengerReservation
from src.services.rac_service import RACService
from src.services.waitlist_service import WaitlistService
from src.services.promotion_service import PromotionService


class TestPromotionService(unittest.TestCase):

    def setUp(self):
        self.rac_service = RACService(rac_limit=2)
        self.waitlist_service = WaitlistService()

        self.promotion_service = PromotionService(
            self.rac_service,
            self.waitlist_service
        )

        passenger = Passenger(1, "Arun", 25, "Male")
        self.reservation = PassengerReservation(
            passenger, "WL"
        )

        self.waitlist_service.add_passenger(self.reservation)

    def test_promote_waitlist_to_rac(self):
        promoted = self.promotion_service.promote_waitlist_to_rac()

        self.assertEqual(promoted.status, "RAC")
        self.assertEqual(len(self.rac_service.get_rac_list()), 1)
        self.assertEqual(len(self.waitlist_service.get_waitlist()), 0)

    def test_empty_waitlist(self):
        self.waitlist_service.remove_passenger(self.reservation)

        promoted = self.promotion_service.promote_waitlist_to_rac()

        self.assertIsNone(promoted)


if __name__ == "__main__":
    unittest.main()