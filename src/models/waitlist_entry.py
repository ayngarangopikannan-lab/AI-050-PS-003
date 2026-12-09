from dataclasses import dataclass
from datetime import datetime


@dataclass
class WaitlistEntry:
    waiting_number: int
    passenger_id: int
    booking_id: str
    source_station: str
    destination_station: str
    booking_time: datetime