from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional

from .passenger_reservation import PassengerReservation


@dataclass
class Chart:
    train_id: str
    departure_time: datetime
    reservations: List[PassengerReservation] = field(default_factory=list)
    is_finalized: bool = False
    prepared_at: Optional[datetime] = None
    coach_charts: Dict[str, List[Dict[str, Any]]] = field(default_factory=dict)
    final_waitlist: List[Dict[str, Any]] = field(default_factory=list)
    auto_cancelled_waitlist: List[Dict[str, Any]] = field(default_factory=list)
    converted_quotas: List[Dict[str, Any]] = field(default_factory=list)
