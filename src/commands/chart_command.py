from datetime import datetime

from src.services.chart_service import ChartService


class ChartCommand:

    def __init__(self, booking_service):
        self.booking_service = booking_service
        self.chart_service = ChartService()

    def execute(self):
        train_id = input("Enter train ID: ")

        departure_input = input(
            "Enter departure time (YYYY-MM-DD HH:MM): "
        )

        try:
            departure_time = datetime.strptime(
                departure_input, "%Y-%m-%d %H:%M"
            )

            reservations = []

            for booking_reservations in self.booking_service.reservations.values():
                reservations.extend(booking_reservations)

            chart = self.chart_service.prepare_chart(
                train_id,
                departure_time,
                reservations
            )

            print("\nChart prepared successfully!")
            print("Train ID:", chart.train_id)
            print("Total passengers:", len(chart.reservations))
            print("Chart finalized:", chart.is_finalized)

        except ValueError as error:
            print("Chart preparation failed:", error)