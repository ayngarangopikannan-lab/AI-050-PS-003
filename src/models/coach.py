from dataclasses import dataclass, field
from typing import List

from .berth import Berth


@dataclass
class Coach:
    coach_id: str
    class_type: str
    berths: List[Berth] = field(default_factory=list)
    sequence_number: int = 0
