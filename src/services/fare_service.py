from typing import Any, Dict, Optional

from src.models.fare_breakdown import FareBreakdown


class FareService:

    CLASS_RATES = {
        "SL": 0.50,
        "3A": 1.50,
        "2A": 2.00,
    }

    RESERVATION_FEES = {
        "SL": 20,
        "3A": 40,
        "2A": 60,
    }

    VALID_QUOTAS = {"GENERAL", "LADIES", "SENIOR", "TATKAL"}

    def __init__(
        self,
        fare_config: Optional[Dict[str, Dict[str, Any]]] = None,
        tatkal_premium_rate: float = 0.30,
    ) -> None:
        self.fare_config = fare_config
        self.tatkal_premium_rate = tatkal_premium_rate

    def _get_class_policy(self, class_type: str) -> Dict[str, Any]:
        if self.fare_config is not None:
            if class_type not in self.fare_config:
                raise ValueError("Invalid class")
            return self.fare_config[class_type]

        if class_type not in self.CLASS_RATES:
            raise ValueError("Invalid class")

        is_ac = class_type in ("3A", "2A")
        return {
            "rate_per_km": self.CLASS_RATES[class_type],
            "reservation_fee": self.RESERVATION_FEES[class_type],
            "is_ac": is_ac,
            "minimum_chargeable_distance": 200 if is_ac else 0,
            "gst_rate": 0.05 if is_ac else 0.0,
            "minimum_cancellation_deduction": 0.0,
        }

    def get_minimum_deduction(self, class_type: str) -> float:
        policy = self._get_class_policy(class_type.upper())
        return float(policy.get("minimum_cancellation_deduction", 0.0))

    def calculate_fare_breakdown(
        self,
        distance: int,
        class_type: str,
        quota: str = "GENERAL",
        passenger_age: Optional[int] = None,
        passenger_gender: Optional[str] = None,
    ) -> FareBreakdown:
        class_type = class_type.upper()
        quota = quota.upper()

        policy = self._get_class_policy(class_type)

        if quota not in self.VALID_QUOTAS:
            raise ValueError(f"Invalid quota: {quota}")

        if distance <= 0:
            raise ValueError("Invalid journey distance")

        if passenger_age is not None and passenger_age < 0:
            raise ValueError("Passenger age cannot be negative")

        # Edge case: Child under 5 receives no berth and no fare.
        if passenger_age is not None and passenger_age < 5:
            return FareBreakdown(
                base_fare=0.0,
                reservation_fee=0.0,
                concession=0.0,
                tatkal_premium=0.0,
                gst=0.0,
                total_fare=0.0,
                actual_distance=distance,
                chargeable_distance=0,
            )

        min_dist = int(policy.get("minimum_chargeable_distance", 0))
        chargeable_distance = max(distance, min_dist) if min_dist > 0 else distance

        base_fare = chargeable_distance * float(policy["rate_per_km"])

        concession = 0.0
        # BR-05 & BR-06: Concessions apply only to eligible seniors under SENIOR quota, never TATKAL.
        if quota == "SENIOR" and passenger_age is not None:
            gender_norm = (passenger_gender or "").strip().lower()
            if gender_norm in ("f", "female"):
                if passenger_age >= 58:
                    concession = base_fare * 0.50
            elif gender_norm in ("m", "male", ""):
                if passenger_age >= 60:
                    concession = base_fare * 0.40

        tatkal_premium = 0.0
        if quota == "TATKAL":
            tatkal_premium = base_fare * self.tatkal_premium_rate

        reservation_fee = float(policy["reservation_fee"])

        taxable_amount = (
            base_fare - concession + reservation_fee + tatkal_premium
        )

        gst_rate = float(policy.get("gst_rate", 0.05 if policy.get("is_ac") else 0.0))
        gst = taxable_amount * gst_rate if policy.get("is_ac") else 0.0

        total_fare = round(taxable_amount + gst, 2)

        return FareBreakdown(
            base_fare=round(base_fare, 2),
            reservation_fee=round(reservation_fee, 2),
            concession=round(concession, 2),
            tatkal_premium=round(tatkal_premium, 2),
            gst=round(gst, 2),
            total_fare=total_fare,
            actual_distance=distance,
            chargeable_distance=chargeable_distance,
        )

    def calculate_fare(
        self,
        distance: int,
        class_type: str,
        quota: str = "GENERAL",
        passenger_age: Optional[int] = None,
        passenger_gender: Optional[str] = None,
    ) -> float:
        breakdown = self.calculate_fare_breakdown(
            distance=distance,
            class_type=class_type,
            quota=quota,
            passenger_age=passenger_age,
            passenger_gender=passenger_gender,
        )
        return breakdown.total_fare
