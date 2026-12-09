import unittest

from src.models.passenger import Passenger
from src.models.berth import Berth
from src.models.coach import Coach
from src.services.booking_service import BookingService


class TestBookingService(unittest.TestCase):

    def setUp(self):
        self.service = BookingService()

        self.coach = Coach(
            "S1",
            "SL",
            [
                Berth(1, "S1", "LOWER"),
                Berth(2, "S1", "UPPER")
            ]
        )

    def test_successful_booking(self):
        passengers = [
            Passenger(1, "Arun", 25, "Male")
        ]

        booking, reservations = self.service.book_ticket(
            "B001",
            passengers,
            "Station A",
            "Station D",
            "GENERAL",
            [self.coach],
            0,
            3
        )

        self.assertEqual(booking.booking_id, "B001")
        self.assertEqual(reservations[0].status, "CNF")

    def test_booking_more_than_six_passengers(self):
        passengers = [
            Passenger(i, f"Passenger{i}", 25, "Male")
            for i in range(1, 8)
        ]

        with self.assertRaises(ValueError):
            self.service.book_ticket(
                "B002",
                passengers,
                "Station A",
                "Station D",
                "GENERAL",
                [self.coach],
                0,
                3
            )

    def test_invalid_ladies_quota(self):
        passengers = [
            Passenger(1, "Arun", 25, "Male")
        ]

        with self.assertRaises(ValueError):
            self.service.book_ticket(
                "B003",
                passengers,
                "Station A",
                "Station D",
                "LADIES",
                [self.coach],
                0,
                3
            )


if __name__ == "__main__":
    unittest.main()