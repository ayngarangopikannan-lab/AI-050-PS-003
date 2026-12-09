from typing import List, Optional, Tuple

from src.algorithms.segment_availability import (
    create_journey_mask,
    is_berth_available,
    occupy_berth,
    release_berth,
)
from src.models.berth import Berth
from src.models.coach import Coach
from src.models.rac_allocation import RACAllocation


class RACService:

    def __init__(self, rac_limit: int) -> None:
        self.rac_limit = rac_limit
        self.rac_allocations: List[RACAllocation] = []
        self._sequence_counter: int = 0

    def has_capacity(self) -> bool:
        return len(self.rac_allocations) < self.rac_limit

    def add_passenger(self, allocation: RACAllocation) -> None:
        if len(self.rac_allocations) >= self.rac_limit:
            raise ValueError("RAC capacity is full")

        self._sequence_counter += 1
        if allocation.created_sequence == 0:
            allocation.created_sequence = self._sequence_counter
        self.rac_allocations.append(allocation)

    def find_available_side_lower_slot(
        self,
        coaches: List[Coach],
        start_index: int,
        end_index: int,
    ) -> Optional[Tuple[Berth, int]]:
        """Find a SIDE_LOWER berth and slot (0 or 1) compatible with [start_index, end_index)."""
        if not self.has_capacity():
            return None

        requested_mask = create_journey_mask(start_index, end_index)

        for coach in coaches:
            for berth in coach.berths:
                if berth.berth_type != "SIDE_LOWER":
                    continue
                # Must not conflict with a confirmed allocation on the full berth.
                if not is_berth_available(berth.occupancy_mask, requested_mask):
                    continue
                for slot_idx in (0, 1):
                    if is_berth_available(berth.rac_slot_masks[slot_idx], requested_mask):
                        return berth, slot_idx

        return None

    def allocate_rac(
        self,
        coaches: List[Coach],
        passenger_id: int,
        booking_id: str,
        source_station: str,
        destination_station: str,
        start_index: int,
        end_index: int,
        class_type: str = "SL",
    ) -> Optional[RACAllocation]:
        if not self.has_capacity():
            return None

        found = self.find_available_side_lower_slot(coaches, start_index, end_index)
        if found is None:
            return None

        berth, slot_idx = found
        requested_mask = create_journey_mask(start_index, end_index)
        berth.rac_slot_masks[slot_idx] = occupy_berth(
            berth.rac_slot_masks[slot_idx], requested_mask
        )

        allocation = RACAllocation(
            rac_number=len(self.rac_allocations) + 1,
            passenger_id=passenger_id,
            booking_id=booking_id,
            berth_id=berth.berth_id,
            source_station=source_station,
            destination_station=destination_station,
            coach_id=berth.coach_id,
            class_type=class_type,
            start_index=start_index,
            end_index=end_index,
            slot_index=slot_idx,
        )
        self.add_passenger(allocation)
        return allocation

    def get_rac_list(self) -> List[RACAllocation]:
        return self.rac_allocations

    def remove_passenger(
        self,
        passenger_id: int,
        booking_id: Optional[str] = None,
        coaches: Optional[List[Coach]] = None,
    ) -> RACAllocation:
        for allocation in self.rac_allocations:
            if allocation.passenger_id == passenger_id and (
                booking_id is None or allocation.booking_id == booking_id
            ):
                if coaches is not None and allocation.berth_id:
                    self._release_berth_slot(coaches, allocation)
                self.rac_allocations.remove(allocation)
                self._renumber_rac()
                return allocation

        raise ValueError("RAC passenger not found")

    def _release_berth_slot(
        self, coaches: List[Coach], allocation: RACAllocation
    ) -> None:
        if allocation.end_index <= allocation.start_index:
            return
        mask = create_journey_mask(allocation.start_index, allocation.end_index)
        for coach in coaches:
            for berth in coach.berths:
                if berth.berth_id == allocation.berth_id:
                    berth.rac_slot_masks[allocation.slot_index] = release_berth(
                        berth.rac_slot_masks[allocation.slot_index], mask
                    )
                    return

    def _renumber_rac(self) -> None:
        for idx, alloc in enumerate(self.rac_allocations, start=1):
            alloc.rac_number = idx
