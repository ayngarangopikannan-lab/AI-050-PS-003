from datetime import datetime
from typing import Any, Dict, List, Optional

from src.models.event_log_entry import EventLogEntry


class EventLogService:
    """Records deterministic, sequence-numbered reservation system events."""

    def __init__(self) -> None:
        self._entries: List[EventLogEntry] = []
        self._sequence_counter: int = 0

    def log_event(
        self,
        event_type: str,
        timestamp: Optional[datetime] = None,
        booking_id: Optional[str] = None,
        passenger_id: Optional[int] = None,
        old_status: Optional[str] = None,
        new_status: Optional[str] = None,
        details: str = "",
    ) -> EventLogEntry:
        self._sequence_counter += 1
        entry = EventLogEntry(
            sequence_number=self._sequence_counter,
            event_id=f"EVT-{self._sequence_counter:05d}",
            event_type=event_type,
            timestamp=timestamp or datetime.now(),
            booking_id=booking_id,
            passenger_id=passenger_id,
            old_status=old_status,
            new_status=new_status,
            details=details,
        )
        self._entries.append(entry)
        return entry

    def get_entries(self) -> List[EventLogEntry]:
        return list(self._entries)

    def to_dicts(self) -> List[Dict[str, Any]]:
        return [
            {
                "sequence_number": e.sequence_number,
                "event_id": e.event_id,
                "event_type": e.event_type,
                "timestamp": e.timestamp.isoformat(),
                "booking_id": e.booking_id,
                "passenger_id": e.passenger_id,
                "old_status": e.old_status,
                "new_status": e.new_status,
                "details": e.details,
            }
            for e in self._entries
        ]
