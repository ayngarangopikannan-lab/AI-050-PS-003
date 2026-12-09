from src.models.passenger import Passenger
from src.services.booking_service import BookingService


class BookingCommand:

    def __init__(self, coaches, booking_service):
        self.booking_service = booking_service
        self.coaches = coaches

    def execute(self):
        booking_id = input("Enter booking ID: ")
        name = input("Enter passenger name: ")
        age = int(input("Enter passenger age: "))
        gender = input("Enter gender (Male/Female): ")

        source = input("Enter source station: ")
        destination = input("Enter destination station: ")
        quota = input("Enter quota: ").upper()

        passenger = Passenger(
            1, name, age, gender
        )

        booking, reservations = self.booking_service.book_ticket(
            booking_id,
            [passenger],
            source,
            destination,
            quota,
            self.coaches,
            0,
            3
        )

        print("\nBooking successful!")
        print("Booking ID:", booking.booking_id)
        print("Passenger:", name)
        print("Status:", reservations[0].status)    