from datetime import datetime
from typing import Any, Dict, List, Optional

from src.algorithms.segment_availability import create_journey_mask, release_berth
from src.models.booking import Booking
from src.models.coach import Coach
from src.models.passenger_reservation import PassengerReservation
from src.models.route import Route


class CancellationService:

    def cancel_passenger(self, reservation: PassengerReservation) -> str:
        if reservation.status == "CANCELLED":
            raise ValueError("Passenger ticket already cancelled")

        previous_status = reservation.status
        reservation.status = "CANCELLED"

        return previous_status

    def cancel_booking(
        self,
        booking: Booking,
        reservations: List[PassengerReservation],
        passenger_ids: Optional[List[int]],
        coaches: List[Coach],
        fare_service,
        refund_service,
        rac_service,
        waitlist_service,
        promotion_service,
        reservation_lookup: Dict[tuple, PassengerReservation],
        route: Optional[Route],
        cancellation_time: datetime,
        departure_datetime: datetime,
        is_chart_prepared: bool = False,
        event_log=None,
        berth_eligibility_fn=None,
    ) -> Dict[str, Any]:
        active_reservations = [r for r in reservations if r.status != "CANCELLED"]
        if not active_reservations:
            raise ValueError("Booking is already completely cancelled")

        if passenger_ids is None or len(passenger_ids) == 0:
            targets = list(active_reservations)
        else:
            if len(passenger_ids) != len(set(passenger_ids)):
                raise ValueError("Duplicate passenger IDs in cancellation request")

            by_pid = {r.passenger.passenger_id: r for r in reservations}
            targets = []
            for pid in passenger_ids:
                if pid not in by_pid:
                    raise ValueError(
                        f"Passenger {pid} does not belong to booking {booking.booking_id}"
                    )
                res = by_pid[pid]
                if res.status == "CANCELLED":
                    raise ValueError(
                        f"Passenger {pid} in booking {booking.booking_id} is already cancelled"
                    )
                targets.append(res)

        hours_before_departure = (
            departure_datetime - cancellation_time
        ).total_seconds() / 3600.0

        # Pre-calculate refunds & validate cutoffs before mutating any state
        target_refunds: Dict[int, float] = {}
        min_deduction = fare_service.get_minimum_deduction(booking.class_type)
        for res in targets:
            if res.is_infant:
                target_refunds[res.passenger.passenger_id] = 0.0
            else:
                target_refunds[res.passenger.passenger_id] = (
                    refund_service.calculate_refund(
                        fare=res.fare,
                        hours_before_departure=hours_before_departure,
                        status=res.status,
                        minimum_deduction=min_deduction,
                        quota=booking.quota,
                        is_chart_prepared=is_chart_prepared,
                    )
                )

        cancelled_details: List[Dict[str, Any]] = []

        for res in targets:
            old_status = res.status
            refund = target_refunds[res.passenger.passenger_id]

            if old_status == "CNF" and res.berth_id is not None and not res.is_infant:
                self._release_cnf_berth(coaches, res)
            elif old_status == "RAC" and rac_service is not None:
                rac_service.remove_passenger(
                    passenger_id=res.passenger.passenger_id,
                    booking_id=booking.booking_id,
                    coaches=coaches,
                )
                # Update rac_number on remaining RAC reservations
                for alloc in rac_service.get_rac_list():
                    other_res = reservation_lookup.get(
                        (alloc.booking_id, alloc.passenger_id)
                    )
                    if other_res is not None:
                        other_res.rac_number = alloc.rac_number
            elif old_status == "WL" and waitlist_service is not None:
                waitlist_service.remove_passenger(res)

            res.status = "CANCELLED"
            res.refund = refund
            res.berth_id = None
            res.coach_id = None
            res.waiting_number = None
            res.rac_number = None
            res.rac_slot = None
            booking.refund_total = round(booking.refund_total + refund, 2)

            cancelled_details.append({
                "passenger_id": res.passenger.passenger_id,
                "name": res.passenger.name,
                "previous_status": old_status,
                "new_status": "CANCELLED",
                "refund": refund,
            })

            if event_log is not None:
                event_log.log_event(
                    event_type="CANCELLATION",
                    timestamp=cancellation_time,
                    booking_id=booking.booking_id,
                    passenger_id=res.passenger.passenger_id,
                    old_status=old_status,
                    new_status="CANCELLED",
                    details=f"Refund={refund:.2f}, HoursBeforeDeparture={hours_before_departure:.2f}",
                )

        # BR-12: Partial cancellation recalculation
        remaining = [r for r in reservations if r.status != "CANCELLED"]
        quota_reverted = False
        if not remaining:
            booking.status = "CANCELLED"
        else:
            booking.status = "PARTIALLY_CANCELLED"
            if booking.quota == "SENIOR":
                still_has_senior = any(
                    r.passenger.is_senior_eligible for r in remaining
                )
                if not still_has_senior:
                    quota_reverted = True
                    booking.quota = "GENERAL"
                    distance = (
                        route.get_distance(
                            booking.source_station, booking.destination_station
                        )
                        if route is not None
                        else 100
                    )
                    for r in remaining:
                        r.quota = "GENERAL"
                        if not r.is_infant:
                            bd = fare_service.calculate_fare_breakdown(
                                distance=distance,
                                class_type=r.class_type,
                                quota="GENERAL",
                                passenger_age=r.passenger.age,
                                passenger_gender=r.passenger.gender,
                            )
                            r.fare = bd.total_fare
                            r.fare_breakdown = bd

            booking.fare_total = round(sum(r.fare for r in remaining), 2)

        # BR-09: Run deterministic promotion cycle
        promoted: List[PassengerReservation] = []
        if promotion_service is not None:
            promoted = promotion_service.run_promotion_cycle(
                coaches=coaches,
                reservation_lookup=reservation_lookup,
                event_log=event_log,
                timestamp=cancellation_time,
                berth_eligibility_fn=berth_eligibility_fn,
            )

        return {
            "booking_id": booking.booking_id,
            "booking_status": booking.status,
            "quota": booking.quota,
            "quota_reverted_to_general": quota_reverted,
            "cancelled_passengers": cancelled_details,
            "total_refund": round(sum(d["refund"] for d in cancelled_details), 2),
            "remaining_fare_total": booking.fare_total,
            "promoted_passengers": [
                {
                    "booking_id": p.booking_id,
                    "passenger_id": p.passenger.passenger_id,
                    "name": p.passenger.name,
                    "new_status": p.status,
                    "coach_id": p.coach_id,
                    "berth_id": p.berth_id,
                    "rac_number": p.rac_number,
                }
                for p in promoted
            ],
        }

    @staticmethod
    def _release_cnf_berth(
        coaches: List[Coach], reservation: PassengerReservation
    ) -> None:
        if reservation.end_index <= reservation.start_index:
            return
        mask = create_journey_mask(reservation.start_index, reservation.end_index)
        for coach in coaches:
            for berth in coach.berths:
                if berth.berth_id == reservation.berth_id:
                    berth.occupancy_mask = release_berth(berth.occupancy_mask, mask)
                    return
