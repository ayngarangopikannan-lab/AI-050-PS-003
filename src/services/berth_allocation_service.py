from typing import Dict, List, Optional, Tuple

from src.models.berth import Berth
from src.models.coach import Coach
from src.models.passenger import Passenger, VALID_BERTH_PREFERENCES
from src.services.segment_service import SegmentService


class BerthAllocationService:

    def __init__(self) -> None:
        self.segment_service = SegmentService()

    @staticmethod
    def validate_berth_preference(preference: str) -> str:
        pref = (preference or "NO_PREFERENCE").strip().upper()
        if pref not in VALID_BERTH_PREFERENCES:
            raise ValueError(f"Invalid berth preference: {preference}")
        return pref

    def is_berth_free_for_cnf(
        self, berth: Berth, start_index: int, end_index: int
    ) -> bool:
        if not self.segment_service.check_availability(berth, start_index, end_index):
            return False
        # Side-lower berth cannot be confirmed if any RAC slot overlaps on these segments.
        from src.algorithms.segment_availability import create_journey_mask, is_berth_available

        mask = create_journey_mask(start_index, end_index)
        for rac_mask in getattr(berth, "rac_slot_masks", [0, 0]):
            if not is_berth_available(rac_mask, mask):
                return False
        return True

    def allocate_berth(
        self,
        coaches: List[Coach],
        start_index: int,
        end_index: int,
        preference: str = "NO_PREFERENCE",
        reserve: bool = True,
    ) -> Optional[Berth]:
        pref = self.validate_berth_preference(preference)

        # If a specific preference is requested, search for that exact berth type first.
        if pref != "NO_PREFERENCE":
            for coach in coaches:
                for berth in coach.berths:
                    if berth.berth_type != pref:
                        continue
                    if self.is_berth_free_for_cnf(berth, start_index, end_index):
                        if reserve:
                            self.segment_service.reserve_berth(berth, start_index, end_index)
                        return berth
            return None

        # Best-effort without preference: prefer non-SIDE_LOWER first so SL berths stay open for RAC,
        # then fall back to SIDE_LOWER if needed.
        for include_side_lower in (False, True):
            for coach in coaches:
                for berth in coach.berths:
                    if not include_side_lower and berth.berth_type == "SIDE_LOWER":
                        continue
                    if self.is_berth_free_for_cnf(berth, start_index, end_index):
                        if reserve:
                            self.segment_service.reserve_berth(berth, start_index, end_index)
                        return berth

        return None

    def _find_best_berth_in_coaches(
        self,
        coaches: List[Coach],
        passenger: Passenger,
        start_index: int,
        end_index: int,
        excluded_berth_ids: set,
    ) -> Optional[Berth]:
        pref = self.validate_berth_preference(passenger.berth_preference)

        # Build preference search order per BR-02:
        # Senior men (60+) and women (45+) get LOWER berth priority; others honor explicit pref first.
        candidate_types: List[Optional[str]] = []
        if passenger.has_lower_berth_priority:
            if pref not in ("NO_PREFERENCE", "LOWER"):
                candidate_types.append(pref)
            candidate_types.append("LOWER")
        elif pref != "NO_PREFERENCE":
            candidate_types.append(pref)

        # Try preferred berth types in order
        for target_type in candidate_types:
            for coach in coaches:
                for berth in coach.berths:
                    if berth.berth_id in excluded_berth_ids:
                        continue
                    if berth.berth_type == target_type and self.is_berth_free_for_cnf(
                        berth, start_index, end_index
                    ):
                        return berth

        # Best-effort fallback: any available berth (non-SIDE_LOWER first, then SIDE_LOWER)
        for include_side_lower in (False, True):
            for coach in coaches:
                for berth in coach.berths:
                    if berth.berth_id in excluded_berth_ids:
                        continue
                    if not include_side_lower and berth.berth_type == "SIDE_LOWER":
                        continue
                    if self.is_berth_free_for_cnf(berth, start_index, end_index):
                        return berth

        return None

    def allocate_group_berths(
        self,
        coaches: List[Coach],
        passengers: List[Passenger],
        start_index: int,
        end_index: int,
    ) -> Dict[int, Optional[Berth]]:
        """Allocate CNF berths for a booking respecting BR-02 and BR-03.

        Returns mapping passenger_id -> allocated Berth (or None if not confirmed / infant).
        """
        for p in passengers:
            self.validate_berth_preference(p.berth_preference)

        has_child_under_12 = any(p.is_child_under_12 for p in passengers)
        adults = [p for p in passengers if p.is_adult]
        if has_child_under_12 and not adults:
            raise ValueError(
                "Child under 12 must be accompanied by at least one adult (age >= 18)"
            )

        berth_passengers = [p for p in passengers if not p.is_infant]
        result: Dict[int, Optional[Berth]] = {p.passenger_id: None for p in passengers}

        if not berth_passengers:
            return result

        # BR-02 priority ordering: lower-berth priority passengers first, then others in booking order.
        priority_passengers = [
            p for p in berth_passengers if p.has_lower_berth_priority
        ]
        other_passengers = [
            p for p in berth_passengers if not p.has_lower_berth_priority
        ]
        ordered_passengers = priority_passengers + other_passengers

        # BR-03: Prefer keeping all family members in the same coach.
        for coach in coaches:
            free_count = sum(
                1
                for b in coach.berths
                if self.is_berth_free_for_cnf(b, start_index, end_index)
            )
            if free_count >= len(ordered_passengers):
                tentative: Dict[int, Berth] = {}
                used_ids: set = set()
                for p in ordered_passengers:
                    berth = self._find_best_berth_in_coaches(
                        [coach], p, start_index, end_index, used_ids
                    )
                    if berth is not None:
                        tentative[p.passenger_id] = berth
                        used_ids.add(berth.berth_id)

                if len(tentative) == len(ordered_passengers):
                    for p_id, berth in tentative.items():
                        self.segment_service.reserve_berth(berth, start_index, end_index)
                        result[p_id] = berth
                    return result

        # Fallback: allocate across coaches while ensuring children (5 <= age < 12)
        # are never confirmed in a coach without an accompanying adult from the booking.
        children_5_to_11 = [p for p in ordered_passengers if p.is_child_under_12]
        if not children_5_to_11:
            used_ids = set()
            for p in ordered_passengers:
                berth = self._find_best_berth_in_coaches(
                    coaches, p, start_index, end_index, used_ids
                )
                if berth is not None:
                    used_ids.add(berth.berth_id)
                    self.segment_service.reserve_berth(berth, start_index, end_index)
                    result[p.passenger_id] = berth
            return result

        # With children under 12 and split coaches: pair at least one adult with children in same coach.
        coach_free_berths: List[Tuple[Coach, int]] = [
            (
                c,
                sum(
                    1
                    for b in c.berths
                    if self.is_berth_free_for_cnf(b, start_index, end_index)
                ),
            )
            for c in coaches
        ]

        # Try pairing children with an adult in the coach with most free berths (>= 2)
        used_ids = set()
        tentative_allocs: Dict[int, Berth] = {}

        # Sort coaches by descending free berths (keeping deterministic tie-break)
        sorted_coaches = [
            c for c, cnt in sorted(coach_free_berths, key=lambda x: -x[1]) if cnt > 0
        ]

        if sorted_coaches:
            # Put first adult + as many children as fit in the largest-capacity coach
            primary_adult = adults[0]
            remaining_order = [primary_adult] + [
                p for p in ordered_passengers if p.passenger_id != primary_adult.passenger_id
            ]
            # Prioritize placing children right after primary_adult
            remaining_order = (
                [primary_adult]
                + [p for p in children_5_to_11]
                + [
                    p
                    for p in ordered_passengers
                    if p.passenger_id != primary_adult.passenger_id
                    and not p.is_child_under_12
                ]
            )

            for p in remaining_order:
                if p.is_child_under_12:
                    # Child must share coach with an already-placed adult
                    adult_coaches = [
                        c
                        for c in sorted_coaches
                        if any(
                            tentative_allocs[a.passenger_id].coach_id == c.coach_id
                            for a in adults
                            if a.passenger_id in tentative_allocs
                        )
                    ]
                    berth = self._find_best_berth_in_coaches(
                        adult_coaches, p, start_index, end_index, used_ids
                    )
                else:
                    berth = self._find_best_berth_in_coaches(
                        sorted_coaches, p, start_index, end_index, used_ids
                    )

                if berth is not None:
                    tentative_allocs[p.passenger_id] = berth
                    used_ids.add(berth.berth_id)

        for p_id, berth in tentative_allocs.items():
            self.segment_service.reserve_berth(berth, start_index, end_index)
            result[p_id] = berth

        return result
