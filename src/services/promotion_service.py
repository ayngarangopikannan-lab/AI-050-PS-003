from datetime import datetime
from typing import Dict, List, Optional

from src.algorithms.segment_availability import (
    create_journey_mask,
    is_berth_available,
    occupy_berth,
    release_berth,
)
from src.models.berth import Berth
from src.models.coach import Coach
from src.models.passenger_reservation import PassengerReservation
from src.models.rac_allocation import RACAllocation


class PromotionService:

    def __init__(self, rac_service, waitlist_service) -> None:
        self.rac_service = rac_service
        self.waitlist_service = waitlist_service

    def promote_waitlist_to_rac(
        self,
        coaches: Optional[List[Coach]] = None,
        event_log=None,
        timestamp: Optional[datetime] = None,
    ) -> Optional[PassengerReservation]:
        waitlist = self.waitlist_service.get_waitlist()

        if not waitlist:
            return None

        if len(self.rac_service.get_rac_list()) >= self.rac_service.rac_limit:
            return None

        # Legacy simple mode when no physical coaches are provided (preserves unit test contract).
        if coaches is None:
            passenger = waitlist[0]
            allocation = RACAllocation(
                rac_number=len(self.rac_service.get_rac_list()) + 1,
                passenger_id=passenger.passenger.passenger_id,
                booking_id=passenger.booking_id or str(passenger.passenger.passenger_id),
                berth_id=0,
                source_station=passenger.source_station,
                destination_station=passenger.destination_station,
                start_index=passenger.start_index,
                end_index=passenger.end_index,
                class_type=passenger.class_type,
            )
            self.rac_service.add_passenger(allocation)
            self.waitlist_service.remove_passenger(passenger)
            passenger.status = "RAC"
            passenger.waiting_number = None
            passenger.rac_number = allocation.rac_number
            return passenger

        # BR-09: Scan waitlist in deterministic order; if earliest candidate's segments do not fit,
        # check the next eligible candidate.
        ordered_wl = sorted(
            waitlist,
            key=lambda r: (r.created_sequence, r.waiting_number or 0),
        )
        for candidate in ordered_wl:
            allocation = self.rac_service.allocate_rac(
                coaches=coaches,
                passenger_id=candidate.passenger.passenger_id,
                booking_id=candidate.booking_id,
                source_station=candidate.source_station,
                destination_station=candidate.destination_station,
                start_index=candidate.start_index,
                end_index=candidate.end_index,
                class_type=candidate.class_type,
            )
            if allocation is None:
                continue

            self.waitlist_service.remove_passenger(candidate)
            old_status = candidate.status
            candidate.status = "RAC"
            candidate.waiting_number = None
            candidate.rac_number = allocation.rac_number
            candidate.berth_id = allocation.berth_id
            candidate.coach_id = allocation.coach_id
            candidate.rac_slot = allocation.slot_index

            if event_log is not None:
                event_log.log_event(
                    event_type="WL_PROMOTION",
                    timestamp=timestamp,
                    booking_id=candidate.booking_id,
                    passenger_id=candidate.passenger.passenger_id,
                    old_status=old_status,
                    new_status="RAC",
                    details=(
                        f"Promoted from WL to RAC #{allocation.rac_number} "
                        f"on {allocation.coach_id}-{allocation.berth_id} (slot {allocation.slot_index})"
                    ),
                )
            return candidate

        return None

    def _find_cnf_berth_for_rac(
        self,
        coaches: List[Coach],
        allocation: RACAllocation,
        berth_eligibility_fn=None,
    ) -> Optional[Berth]:
        req_mask = create_journey_mask(allocation.start_index, allocation.end_index)

        def is_clean_full_berth(b: Berth) -> bool:
            if not is_berth_available(b.occupancy_mask, req_mask):
                return False
            for slot_mask in b.rac_slot_masks:
                if not is_berth_available(slot_mask, req_mask):
                    return False
            if berth_eligibility_fn is not None and not berth_eligibility_fn(b, allocation):
                return False
            return True

        # 1. Prefer a full non-SL berth in the same coach, then other coaches, then clean SL berths.
        same_coach = [c for c in coaches if c.coach_id == allocation.coach_id]
        other_coaches = [c for c in coaches if c.coach_id != allocation.coach_id]

        for coach_group in (same_coach, other_coaches):
            for include_sl in (False, True):
                for coach in coach_group:
                    for berth in coach.berths:
                        if not include_sl and berth.berth_type == "SIDE_LOWER":
                            continue
                        if is_clean_full_berth(berth):
                            return berth

        # 2. If no other berth is free, check if the passenger's OWN side-lower berth
        # has the other slot free on their segments so they can upgrade in-place.
        for coach in coaches:
            for berth in coach.berths:
                if berth.berth_id == allocation.berth_id:
                    other_slot = 1 - allocation.slot_index
                    if is_berth_available(berth.occupancy_mask, req_mask) and is_berth_available(
                        berth.rac_slot_masks[other_slot], req_mask
                    ):
                        if berth_eligibility_fn is None or berth_eligibility_fn(berth, allocation):
                            return berth

        return None

    def promote_rac_to_cnf(
        self,
        coaches: List[Coach],
        reservation_lookup: Dict[tuple, PassengerReservation],
        event_log=None,
        timestamp: Optional[datetime] = None,
        berth_eligibility_fn=None,
    ) -> Optional[PassengerReservation]:
        rac_list = sorted(
            list(self.rac_service.get_rac_list()),
            key=lambda a: (a.created_sequence, a.rac_number),
        )
        for allocation in rac_list:
            if allocation.end_index <= allocation.start_index:
                continue

            target_berth = self._find_cnf_berth_for_rac(
                coaches, allocation, berth_eligibility_fn=berth_eligibility_fn
            )
            if target_berth is None:
                continue

            # Release RAC slot first, then reserve full CNF berth
            self.rac_service.remove_passenger(
                passenger_id=allocation.passenger_id,
                booking_id=allocation.booking_id,
                coaches=coaches,
            )
            req_mask = create_journey_mask(allocation.start_index, allocation.end_index)
            target_berth.occupancy_mask = occupy_berth(target_berth.occupancy_mask, req_mask)

            res = reservation_lookup.get((allocation.booking_id, allocation.passenger_id))
            if res is not None:
                old_status = res.status
                res.status = "CNF"
                res.berth_id = target_berth.berth_id
                res.coach_id = target_berth.coach_id
                res.rac_number = None
                res.rac_slot = None

                # Renumber remaining RAC reservation objects to match updated rac_allocations
                for a in self.rac_service.get_rac_list():
                    other_res = reservation_lookup.get((a.booking_id, a.passenger_id))
                    if other_res is not None:
                        other_res.rac_number = a.rac_number

                if event_log is not None:
                    event_log.log_event(
                        event_type="RAC_PROMOTION",
                        timestamp=timestamp,
                        booking_id=res.booking_id,
                        passenger_id=res.passenger.passenger_id,
                        old_status=old_status,
                        new_status="CNF",
                        details=(
                            f"Promoted from RAC to CNF on {target_berth.coach_id}-{target_berth.berth_id}"
                        ),
                    )
                return res

        return None

    def run_promotion_cycle(
        self,
        coaches: List[Coach],
        reservation_lookup: Dict[tuple, PassengerReservation],
        event_log=None,
        timestamp: Optional[datetime] = None,
        berth_eligibility_fn=None,
    ) -> List[PassengerReservation]:
        """Run BR-09 promotion loop until convergence: RAC->CNF, then WL->RAC."""
        promoted: List[PassengerReservation] = []

        while True:
            changed = False

            while True:
                rac_promoted = self.promote_rac_to_cnf(
                    coaches=coaches,
                    reservation_lookup=reservation_lookup,
                    event_log=event_log,
                    timestamp=timestamp,
                    berth_eligibility_fn=berth_eligibility_fn,
                )
                if rac_promoted is None:
                    break
                promoted.append(rac_promoted)
                changed = True

            while self.rac_service.has_capacity():
                wl_promoted = self.promote_waitlist_to_rac(
                    coaches=coaches,
                    event_log=event_log,
                    timestamp=timestamp,
                )
                if wl_promoted is None:
                    break
                promoted.append(wl_promoted)
                changed = True

            if not changed:
                break

        return promoted
