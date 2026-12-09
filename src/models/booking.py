from dataclasses import dataclass, field
from datetime import datetime
from typing import List

from .passenger import Passenger


@dataclass
class Booking:
    booking_id: str
    passengers: List[Passenger]
    source_station: str
    destination_station: str
    quota: str
    booking_time: datetime = field(default_factory=datetime.now)
    class_type: str = "SL"
    fare_total: float = 0.0
    refund_total: float = 0.0
    created_sequence: int = 0
    status: str = "ACTIVE"
    original_quota: str = ""
