from dataclasses import dataclass
from typing import Optional

from .fare_breakdown import FareBreakdown
from .passenger import Passenger


@dataclass
class PassengerReservation:
    passenger: Passenger
    status: str = "WL"
    berth_id: Optional[int] = None
    coach_id: Optional[str] = None
    waiting_number: Optional[int] = None
    rac_number: Optional[int] = None
    booking_id: str = ""
    source_station: str = ""
    destination_station: str = ""
    start_index: int = 0
    end_index: int = 0
    class_type: str = "SL"
    quota: str = "GENERAL"
    fare: float = 0.0
    refund: float = 0.0
    fare_breakdown: Optional[FareBreakdown] = None
    rac_slot: Optional[int] = None
    created_sequence: int = 0
    is_infant: bool = False
    pool_quota: str = ""

