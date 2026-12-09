from enum import Enum


class BookingStatus(Enum):
    CONFIRMED = "CNF"
    RAC = "RAC"
    WAITLISTED = "WL"
    CANCELLED = "CANCELLED"