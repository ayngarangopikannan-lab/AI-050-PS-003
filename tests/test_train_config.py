import copy
import json
from pathlib import Path
import tempfile
import unittest

from src.config.train_config import (
    TrainConfigError,
    load_train_from_dict,
    load_train_from_json,
)


class TestTrainConfig(unittest.TestCase):

    def setUp(self):
        self.sample_path = Path("data/sample_train.json")
        self.base_data = json.loads(self.sample_path.read_text(encoding="utf-8"))

    def test_load_valid_sample_train(self):
        train = load_train_from_json(self.sample_path)
        self.assertEqual(train.train_id, "12601")
        self.assertEqual(len(train.route.stations), 12)
        self.assertEqual(train.classes, ["SL", "3A", "2A"])
        self.assertEqual(len(train.coaches), 5)

    def test_missing_config_file(self):
        with self.assertRaises(TrainConfigError):
            load_train_from_json("data/does_not_exist.json")

    def test_malformed_json_file(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            bad_path = Path(tmpdir) / "bad.json"
            bad_path.write_text("{bad json", encoding="utf-8")
            with self.assertRaises(TrainConfigError):
                load_train_from_json(bad_path)

    def test_duplicate_station_id(self):
        data = copy.deepcopy(self.base_data)
        data["stations"][1]["station_id"] = data["stations"][0]["station_id"]
        with self.assertRaises(TrainConfigError):
            load_train_from_dict(data)

    def test_invalid_route_distance_order(self):
        data = copy.deepcopy(self.base_data)
        data["stations"][2]["distance_from_origin"] = data["stations"][1]["distance_from_origin"]
        with self.assertRaises(TrainConfigError):
            load_train_from_dict(data)

    def test_duplicate_coach_id(self):
        data = copy.deepcopy(self.base_data)
        data["coaches"][1]["coach_id"] = data["coaches"][0]["coach_id"]
        with self.assertRaises(TrainConfigError):
            load_train_from_dict(data)

    def test_duplicate_berth_id(self):
        data = copy.deepcopy(self.base_data)
        data["coaches"][1]["berths"][0]["berth_id"] = data["coaches"][0]["berths"][0]["berth_id"]
        with self.assertRaises(TrainConfigError):
            load_train_from_dict(data)

    def test_invalid_class_in_config(self):
        data = copy.deepcopy(self.base_data)
        data["classes"].append("1A")
        with self.assertRaises(TrainConfigError):
            load_train_from_dict(data)

    def test_missing_fare_configuration(self):
        data = copy.deepcopy(self.base_data)
        del data["fare_rates"]["2A"]
        with self.assertRaises(TrainConfigError):
            load_train_from_dict(data)

    def test_invalid_berth_type(self):
        data = copy.deepcopy(self.base_data)
        data["coaches"][0]["berths"][0]["berth_type"] = "RECLINER"
        with self.assertRaises(TrainConfigError):
            load_train_from_dict(data)

    def test_invalid_quota_configuration(self):
        data = copy.deepcopy(self.base_data)
        data["quotas"]["SL"]["GENERAL"] = 999
        with self.assertRaises(TrainConfigError):
            load_train_from_dict(data)


if __name__ == "__main__":
    unittest.main()
