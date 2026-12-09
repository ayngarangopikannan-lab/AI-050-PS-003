import unittest

from src.models.passenger import Passenger
from src.models.passenger_reservation import PassengerReservation
from src.services.waitlist_service import WaitlistService


class TestWaitlistService(unittest.TestCase):

    def setUp(self):
        self.service = WaitlistService()

        self.passenger1 = Passenger(1, "Arun", 25, "Male")
        self.passenger2 = Passenger(2, "Kumar", 30, "Male")

        self.reservation1 = PassengerReservation(
            self.passenger1, "WL"
        )
        self.reservation2 = PassengerReservation(
            self.passenger2, "WL"
        )

    def test_add_passenger(self):
        self.service.add_passenger(self.reservation1)

        self.assertEqual(self.reservation1.waiting_number, 1)

    def test_waitlist_order(self):
        self.service.add_passenger(self.reservation1)
        self.service.add_passenger(self.reservation2)

        self.assertEqual(len(self.service.get_waitlist()), 2)
        self.assertEqual(self.reservation2.waiting_number, 2)

    def test_remove_passenger(self):
        self.service.add_passenger(self.reservation1)
        self.service.add_passenger(self.reservation2)

        self.service.remove_passenger(self.reservation1)

        self.assertEqual(len(self.service.get_waitlist()), 1)
        self.assertEqual(self.reservation2.waiting_number, 1)


if __name__ == "__main__":
    unittest.main()