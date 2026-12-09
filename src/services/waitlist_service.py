from typing import List, Optional

from src.models.passenger_reservation import PassengerReservation


class WaitlistService:

    def __init__(self, wl_limit: Optional[int] = None) -> None:
        self.wl_limit = wl_limit
        self.waitlist: List[PassengerReservation] = []

    def has_capacity(self, count: int = 1) -> bool:
        if self.wl_limit is None:
            return True
        return len(self.waitlist) + count <= self.wl_limit

    def add_passenger(self, reservation: PassengerReservation) -> None:
        if reservation.status != "WL":
            raise ValueError("Passenger is not waitlisted")

        if self.wl_limit is not None and len(self.waitlist) >= self.wl_limit:
            raise ValueError("Waitlist capacity is full")

        self.waitlist.append(reservation)
        reservation.waiting_number = len(self.waitlist)

    def get_waitlist(self) -> List[PassengerReservation]:
        return self.waitlist

    def remove_passenger(self, reservation: PassengerReservation) -> None:
        if reservation not in self.waitlist:
            raise ValueError("Passenger not found in waitlist")

        self.waitlist.remove(reservation)

        for index, passenger in enumerate(self.waitlist, start=1):
            passenger.waiting_number = index
