from dataclasses import dataclass


@dataclass
class Station:
    station_id: int
    name: str
    distance_from_origin: int
    station_code: str = ""
    sequence_number: int = 0
