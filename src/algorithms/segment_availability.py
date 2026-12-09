def create_journey_mask(start_index: int, end_index: int) -> int:
    if start_index < 0 or end_index <= start_index:
        raise ValueError("Invalid journey segments")

    number_of_segments = end_index - start_index
    return ((1 << number_of_segments) - 1) << start_index


def is_berth_available(occupancy_mask: int, requested_mask: int) -> bool:
    return (occupancy_mask & requested_mask) == 0


def occupy_berth(occupancy_mask: int, requested_mask: int) -> int:
    if not is_berth_available(occupancy_mask, requested_mask):
        raise ValueError("Berth is already occupied")

    return occupancy_mask | requested_mask


def release_berth(occupancy_mask: int, requested_mask: int) -> int:
    return occupancy_mask & ~requested_mask