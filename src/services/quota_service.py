from datetime import datetime, timedelta
from typing import Dict, List, Optional


class QuotaService:

    VALID_QUOTAS = {"GENERAL", "LADIES", "SENIOR", "TATKAL"}

    def __init__(self, quota_config: Optional[Dict[str, Dict[str, int]]] = None) -> None:
        # Deep copy per-class capacities if provided
        self.quota_capacities: Dict[str, Dict[str, int]] = {}
        self.quota_used: Dict[str, Dict[str, int]] = {}
        if quota_config:
            for class_type, quotas in quota_config.items():
                c_upper = class_type.upper()
                self.quota_capacities[c_upper] = {
                    q.upper(): int(cap) for q, cap in quotas.items()
                }
                self.quota_used[c_upper] = {q.upper(): 0 for q in quotas}

    def validate_quota(self, passengers, quota: str) -> bool:
        quota = quota.upper()

        if quota == "GENERAL":
            return True

        if quota == "LADIES":
            return all(
                passenger.gender.strip().lower() in ("female", "f")
                for passenger in passengers
            )

        if quota == "SENIOR":
            return any(
                (p.gender.strip().lower() in ("male", "m") and p.age >= 60)
                or (p.gender.strip().lower() in ("female", "f") and p.age >= 58)
                for p in passengers
            )

        if quota == "TATKAL":
            return True

        raise ValueError(f"Invalid quota: {quota}")

    def validate_tatkal_timing(
        self,
        booking_time: datetime,
        departure_datetime: Optional[datetime],
        open_days_before: int = 1,
    ) -> None:
        if departure_datetime is None:
            return
        tatkal_open_time = departure_datetime - timedelta(days=open_days_before)
        if booking_time < tatkal_open_time:
            raise ValueError(
                f"Tatkal booking opens at {tatkal_open_time.isoformat()}; cannot book at {booking_time.isoformat()}"
            )

    def has_configured_quotas(self, class_type: str) -> bool:
        return class_type.upper() in self.quota_capacities

    def get_remaining_capacity(self, class_type: str, quota: str) -> Optional[int]:
        c_upper = class_type.upper()
        q_upper = quota.upper()
        if c_upper not in self.quota_capacities:
            return None
        cap = self.quota_capacities[c_upper].get(q_upper, 0)
        used = self.quota_used[c_upper].get(q_upper, 0)
        return max(0, cap - used)

    def consume_quota(self, class_type: str, quota: str, count: int = 1) -> bool:
        c_upper = class_type.upper()
        q_upper = quota.upper()
        if c_upper not in self.quota_capacities:
            return True
        remaining = self.get_remaining_capacity(c_upper, q_upper)
        if remaining is None or remaining < count:
            return False
        self.quota_used[c_upper][q_upper] += count
        return True

    def release_quota(self, class_type: str, quota: str, count: int = 1) -> None:
        c_upper = class_type.upper()
        q_upper = quota.upper()
        if c_upper not in self.quota_used:
            return
        self.quota_used[c_upper][q_upper] = max(
            0, self.quota_used[c_upper].get(q_upper, 0) - count
        )

    def convert_unused_ladies_to_general(self, class_type: str) -> int:
        c_upper = class_type.upper()
        if c_upper not in self.quota_capacities:
            return 0
        unused = self.get_remaining_capacity(c_upper, "LADIES") or 0
        if unused > 0:
            self.quota_capacities[c_upper]["LADIES"] -= unused
            self.quota_capacities[c_upper]["GENERAL"] = (
                self.quota_capacities[c_upper].get("GENERAL", 0) + unused
            )
        return unused

    def convert_all_unused_ladies_to_general(self) -> Dict[str, int]:
        converted: Dict[str, int] = {}
        for class_type in list(self.quota_capacities.keys()):
            amt = self.convert_unused_ladies_to_general(class_type)
            if amt > 0:
                converted[class_type] = amt
        return converted
