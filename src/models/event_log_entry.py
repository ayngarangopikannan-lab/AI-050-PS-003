from dataclasses import dataclass
from datetime import datetime
from typing import Optional


@dataclass
class EventLogEntry:
    sequence_number: int
    event_id: str
    event_type: str
    timestamp: datetime
    booking_id: Optional[str] = None
    passenger_id: Optional[int] = None
    old_status: Optional[str] = None
    new_status: Optional[str] = None
    details: str = ""
