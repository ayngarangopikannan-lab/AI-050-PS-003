from dataclasses import dataclass


@dataclass
class Quota:
    quota_id: str
    name: str
    capacity: int
    concession_allowed: bool = True