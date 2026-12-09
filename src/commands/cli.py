from src.commands.booking_command import BookingCommand
from src.models.berth import Berth
from src.models.coach import Coach
from src.services.booking_service import BookingService
from src.commands.cancellation_command import CancellationCommand
from src.commands.chart_command import ChartCommand


def create_coaches():
    berths = [
        Berth(1, "S1", "LOWER"),
        Berth(2, "S1", "MIDDLE"),
        Berth(3, "S1", "UPPER"),
        Berth(4, "S1", "SIDE_LOWER"),
        Berth(5, "S1", "SIDE_UPPER")
    ]

    return [Coach("S1", "SL", berths)]


def display_menu():
    print("\n===== TRAIN RESERVATION SYSTEM =====")
    print("1. Book Ticket")
    print("2. Cancel Ticket")
    print("3. View Bookings")
    print("4. View Waiting List")
    print("5. Prepare Chart")
    print("6. Exit")


def run_cli():
    coaches = create_coaches()
    booking_service = BookingService()

    while True:
        display_menu()
        choice = input("Enter your choice: ")

        if choice == "1":
            try:
                command = BookingCommand(coaches, booking_service)
                command.execute()
            except (ValueError, TypeError) as error:
                print("Booking failed:", error)
        elif choice == "2":
            try:
                command = CancellationCommand(booking_service)
                command.execute()
            except (ValueError, TypeError) as error:
                print("Cancellation failed:", error)
        elif choice == "3":
            if not booking_service.bookings:
                print("No bookings found.")
            else:
                print("\n===== BOOKING DETAILS =====")

                for booking in booking_service.bookings:
                    print("Booking ID:", booking.booking_id)
                    print("Source:", booking.source_station)
                    print("Destination:", booking.destination_station)
                    print("Quota:", booking.quota)
                    print("--------------------------")
        elif choice == "4":
            found = False

            print("\n===== WAITING LIST =====")

            for booking_id, reservations in booking_service.reservations.items():
                for reservation in reservations:
                    if reservation.status == "WL":
                        found = True
                        print("Booking ID:", booking_id)
                        print("Passenger:", reservation.passenger.name)
                        print("Waiting Number:", reservation.waiting_number)
                        print("----------------------")

            if not found:
                print("No passengers in waiting list.")
        elif choice == "5":
            try:
                command = ChartCommand(booking_service)
                command.execute()
            except (ValueError, TypeError) as error:
                print("Chart preparation failed:", error)
        elif choice == "6":
            print("Thank you for using the system!\n")
            break
        else:
            print("Invalid choice. Try again.")