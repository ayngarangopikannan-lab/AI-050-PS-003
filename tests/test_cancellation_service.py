import unittest

from src.models.passenger import Passenger
from src.models.passenger_reservation import PassengerReservation
from src.services.cancellation_service import CancellationService


class TestCancellationService(unittest.TestCase):

    def setUp(self):
        self.service = CancellationService()
        passenger = Passenger(1, "Arun", 25, "Male")
        self.reservation = PassengerReservation(
            passenger=passenger,
            status="CNF"
        )

    def test_cancel_confirmed_ticket(self):
        previous_status = self.service.cancel_passenger(
            self.reservation
        )

        self.assertEqual(previous_status, "CNF")
        self.assertEqual(self.reservation.status, "CANCELLED")

    def test_cancel_already_cancelled_ticket(self):
        self.service.cancel_passenger(self.reservation)

        with self.assertRaises(ValueError):
            self.service.cancel_passenger(self.reservation)


if __name__ == "__main__":
    unittest.main()