from dataclasses import dataclass
from datetime import datetime


@dataclass
class CancellationRecord:
    cancellation_id: str
    booking_id: str
    passenger_id: int
    refund_amount: float
    cancellation_time: datetime