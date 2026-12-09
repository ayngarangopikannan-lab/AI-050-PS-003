from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

from src.models.booking import Booking
from src.models.chart import Chart
from src.models.passenger_reservation import PassengerReservation
from src.models.train import Train


class ChartService:

    def __init__(self, chart_hours_before: int = 4) -> None:
        self.chart_hours_before = chart_hours_before
        self.is_finalized = False

    def prepare_chart(
        self,
        train_id: str,
        departure_time: datetime,
        reservations: List[PassengerReservation],
        current_time: Optional[datetime] = None,
    ) -> Chart:
        chart_time = departure_time - timedelta(hours=self.chart_hours_before)
        now = current_time or datetime.now()

        if now < chart_time:
            raise ValueError("Chart preparation time has not arrived")

        if self.is_finalized:
            raise ValueError("Chart has already been prepared")

        self.is_finalized = True
        return Chart(
            train_id=train_id,
            departure_time=departure_time,
            reservations=reservations,
            is_finalized=True,
            prepared_at=now,
        )

    def finalize_train_chart(
        self,
        train: Train,
        bookings: List[Booking],
        reservations_by_booking: Dict[str, List[PassengerReservation]],
        reservation_lookup: Dict[tuple, PassengerReservation],
        quota_service,
        rac_services: Dict[str, Any],
        waitlist_services: Dict[str, Any],
        promotion_services: Dict[str, Any],
        refund_service,
        event_log=None,
        current_time: Optional[datetime] = None,
    ) -> Chart:
        if train.departure_datetime is None:
            raise ValueError("Train departure_datetime is required")

        now = current_time or datetime.now()
        chart_time = train.departure_datetime - timedelta(hours=self.chart_hours_before)

        if now < chart_time:
            raise ValueError("Chart preparation time has not arrived")

        if self.is_finalized:
            raise ValueError("Chart has already been prepared")

        # 1. BR-04: Convert unused LADIES quota into GENERAL per class
        converted_map = quota_service.convert_all_unused_ladies_to_general()
        converted_quotas: List[Dict[str, Any]] = []
        for class_type, count in converted_map.items():
            converted_quotas.append({
                "class_type": class_type,
                "from_quota": "LADIES",
                "to_quota": "GENERAL",
                "converted_berths": count,
            })
            if event_log is not None:
                event_log.log_event(
                    event_type="QUOTA_CONVERSION",
                    timestamp=now,
                    details=f"Class={class_type}: Converted {count} unused LADIES berths to GENERAL",
                )

        # 2. BR-07 & BR-09: Upgrade eligible RAC passengers to vacant full berths,
        # and then promote eligible WL->RAC (and into converted LADIES/GENERAL berths if capacity permits).
        for class_type in train.classes:
            class_coaches = [c for c in train.coaches if c.class_type == class_type]
            promo_svc = promotion_services.get(class_type)
            if promo_svc is None:
                continue

            # Step 2a: Upgrade existing RAC passengers into any physically vacant full berths
            while True:
                promoted = promo_svc.promote_rac_to_cnf(
                    coaches=class_coaches,
                    reservation_lookup=reservation_lookup,
                    event_log=event_log,
                    timestamp=now,
                    berth_eligibility_fn=None,
                )
                if promoted is None:
                    break

            # Step 2b: Promote WL -> RAC into freed RAC slots, and allow WL->RAC->CNF only within quota cap
            def chart_quota_eligible(berth, allocation):
                if not quota_service.has_configured_quotas(class_type):
                    return True
                res = reservation_lookup.get((allocation.booking_id, allocation.passenger_id))
                q = (res.pool_quota or res.quota) if res is not None else "GENERAL"
                owned = {
                    r.berth_id
                    for r in reservation_lookup.values()
                    if r.class_type == class_type
                    and r.status == "CNF"
                    and r.berth_id is not None
                    and (r.pool_quota or r.quota) == q
                }
                other_owned = {
                    r.berth_id
                    for r in reservation_lookup.values()
                    if r.class_type == class_type
                    and r.status == "CNF"
                    and r.berth_id is not None
                    and (r.pool_quota or r.quota) != q
                }
                if berth.berth_id in other_owned:
                    return False
                cap = quota_service.quota_capacities[class_type].get(q, 0)
                return berth.berth_id in owned or len(owned) < cap

            promo_svc.run_promotion_cycle(
                coaches=class_coaches,
                reservation_lookup=reservation_lookup,
                event_log=event_log,
                timestamp=now,
                berth_eligibility_fn=chart_quota_eligible,
            )

        # 3. BR-08: Automatically cancel all remaining WL passengers with full refund
        auto_cancelled_wl: List[Dict[str, Any]] = []
        for class_type in train.classes:
            wl_svc = waitlist_services.get(class_type)
            if wl_svc is None:
                continue
            remaining_wl = list(wl_svc.get_waitlist())
            for res in remaining_wl:
                old_status = res.status
                wl_svc.remove_passenger(res)
                full_refund = refund_service.calculate_refund(
                    fare=res.fare,
                    hours_before_departure=0.0,
                    status="WL",
                    quota=res.quota,
                    is_chart_prepared=True,
                    auto_wl_cancel=True,
                )
                res.status = "CANCELLED"
                res.waiting_number = None
                res.refund = full_refund

                booking = next(
                    (b for b in bookings if b.booking_id == res.booking_id), None
                )
                if booking is not None:
                    booking.refund_total = round(booking.refund_total + full_refund, 2)
                    all_cancelled = all(
                        r.status == "CANCELLED"
                        for r in reservations_by_booking.get(booking.booking_id, [])
                    )
                    booking.status = "CANCELLED" if all_cancelled else "PARTIALLY_CANCELLED"

                auto_cancelled_wl.append({
                    "booking_id": res.booking_id,
                    "passenger_id": res.passenger.passenger_id,
                    "name": res.passenger.name,
                    "class_type": class_type,
                    "refund": full_refund,
                })

                if event_log is not None:
                    event_log.log_event(
                        event_type="AUTO_WL_CANCELLATION",
                        timestamp=now,
                        booking_id=res.booking_id,
                        passenger_id=res.passenger.passenger_id,
                        old_status=old_status,
                        new_status="CANCELLED",
                        details=f"Auto-cancelled at chart preparation with full refund={full_refund:.2f}",
                    )

        # 4. Build coach charts and gather finalized active reservations
        all_reservations: List[PassengerReservation] = []
        for b in bookings:
            all_reservations.extend(reservations_by_booking.get(b.booking_id, []))

        coach_charts: Dict[str, List[Dict[str, Any]]] = {}
        for coach in train.coaches:
            berth_entries: List[Dict[str, Any]] = []
            for berth in coach.berths:
                occupants = [
                    {
                        "booking_id": r.booking_id,
                        "passenger_id": r.passenger.passenger_id,
                        "name": r.passenger.name,
                        "age": r.passenger.age,
                        "gender": r.passenger.gender,
                        "status": r.status,
                        "rac_number": r.rac_number,
                        "quota": r.quota,
                        "source": r.source_station,
                        "destination": r.destination_station,
                    }
                    for r in all_reservations
                    if r.status in ("CNF", "RAC") and r.berth_id == berth.berth_id
                ]
                berth_entries.append({
                    "berth_id": berth.berth_id,
                    "berth_number": berth.berth_number,
                    "berth_type": berth.berth_type,
                    "occupancy_mask": berth.occupancy_mask,
                    "occupants": occupants,
                })
            coach_charts[coach.coach_id] = berth_entries

        self.is_finalized = True

        if event_log is not None:
            event_log.log_event(
                event_type="CHART_PREPARATION",
                timestamp=now,
                details=(
                    f"Chart finalized for train {train.train_id}; "
                    f"converted_quotas={len(converted_quotas)}, "
                    f"auto_cancelled_wl={len(auto_cancelled_wl)}"
                ),
            )

        return Chart(
            train_id=train.train_id,
            departure_time=train.departure_datetime,
            reservations=all_reservations,
            is_finalized=True,
            prepared_at=now,
            coach_charts=coach_charts,
            final_waitlist=[],
            auto_cancelled_waitlist=auto_cancelled_wl,
            converted_quotas=converted_quotas,
        )
