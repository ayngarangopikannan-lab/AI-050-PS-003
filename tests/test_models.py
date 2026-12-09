import unittest

from src.models.station import Station
from src.models.passenger import Passenger
from src.models.berth import Berth


class TestModels(unittest.TestCase):

    def test_station_creation(self):
        station = Station(1, "Chennai", 0)
        self.assertEqual(station.name, "Chennai")

    def test_passenger_creation(self):
        passenger = Passenger(1, "Arun", 25, "Male")
        self.assertEqual(passenger.age, 25)

    def test_berth_creation(self):
        berth = Berth(1, "S1", "LOWER")
        self.assertEqual(berth.occupancy_mask, 0)


if __name__ == "__main__":
    unittest.main()