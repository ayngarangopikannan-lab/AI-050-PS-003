from src.services.cancellation_service import CancellationService


class CancellationCommand:

    def __init__(self, booking_service):
        self.booking_service = booking_service
        self.cancellation_service = CancellationService()

    def execute(self):
        booking_id = input("Enter booking ID: ")

        if booking_id not in self.booking_service.reservations:
            print("Booking not found.")
            return

        reservations = self.booking_service.reservations[booking_id]

        for reservation in reservations:
            print(
                reservation.passenger.passenger_id,
                reservation.passenger.name,
                reservation.status
            )

        passenger_id = int(input("Enter passenger ID to cancel: "))

        reservation = next(
            (
                r for r in reservations
                if r.passenger.passenger_id == passenger_id
            ),
            None
        )

        if reservation is None:
            print("Passenger not found.")
            return

        try:
            previous_status = self.cancellation_service.cancel_passenger(
                reservation
            )
            print("Cancellation successful!")
            print("Previous status:", previous_status)
            print("Current status:", reservation.status)

        except ValueError as error:
            print("Cancellation failed:", error)