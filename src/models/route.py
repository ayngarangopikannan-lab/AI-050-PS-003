from dataclasses import dataclass
from typing import List, Tuple

from .station import Station


@dataclass
class Route:
    stations: List[Station]

    def get_station_index(self, station_name: str) -> int:
        if not station_name or not isinstance(station_name, str):
            raise ValueError(f"Station not found: {station_name}")

        target = station_name.strip()
        for index, station in enumerate(self.stations):
            if station.name == target or (
                station.station_code and station.station_code == target
            ):
                return index

        raise ValueError(f"Station not found: {station_name}")

    def get_segment_range(self, source: str, destination: str) -> Tuple[int, int]:
        start = self.get_station_index(source)
        if start >= len(self.stations) - 1:
            raise ValueError(
                f"Cannot book from last station: {source}"
            )
        end = self.get_station_index(destination)
        if start >= end:
            raise ValueError(
                f"Invalid journey direction or same station: {source} -> {destination}"
            )
        return start, end

    def get_distance(self, source: str, destination: str) -> int:
        start, end = self.get_segment_range(source, destination)
        return (
            self.stations[end].distance_from_origin
            - self.stations[start].distance_from_origin
        )
