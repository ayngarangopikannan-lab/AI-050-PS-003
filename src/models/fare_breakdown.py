from dataclasses import dataclass


@dataclass
class FareBreakdown:
    base_fare: float
    reservation_fee: float
    concession: float
    tatkal_premium: float
    gst: float
    total_fare: float
    actual_distance: int = 0
    chargeable_distance: int = 0
    quota_adjustment: float = 0.0
