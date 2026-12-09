from dataclasses import dataclass, field
from typing import List


@dataclass
class Berth:
    berth_id: int
    coach_id: str
    berth_type: str
    occupancy_mask: int = 0
    class_type: str = ""
    berth_number: int = 0
    rac_slot_masks: List[int] = field(default_factory=lambda: [0, 0])
