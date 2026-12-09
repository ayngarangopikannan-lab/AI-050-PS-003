from src.algorithms.segment_availability import (
    create_journey_mask,
    is_berth_available,
    occupy_berth,
    release_berth
)


class SegmentService:

    def check_availability(self, berth, start_index, end_index):
        requested_mask = create_journey_mask(start_index, end_index)

        return is_berth_available(
            berth.occupancy_mask,
            requested_mask
        )

    def reserve_berth(self, berth, start_index, end_index):
        requested_mask = create_journey_mask(start_index, end_index)

        berth.occupancy_mask = occupy_berth(
            berth.occupancy_mask,
            requested_mask
        )

    def free_berth(self, berth, start_index, end_index):
        requested_mask = create_journey_mask(start_index, end_index)

        berth.occupancy_mask = release_berth(
            berth.occupancy_mask,
            requested_mask
        )