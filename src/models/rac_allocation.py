from dataclasses import dataclass
from typing import Optional


@dataclass
class RACAllocation:
    rac_number: int
    passenger_id: int
    booking_id: str
    berth_id: int
    source_station: str
    destination_station: str
    coach_id: str = ""
    class_type: str = "SL"
    start_index: int = 0
    end_index: int = 0
    slot_index: int = 0
    created_sequence: int = 0
