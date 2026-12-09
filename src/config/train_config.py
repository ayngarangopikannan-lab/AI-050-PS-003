from datetime import datetime
import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

from src.models.berth import Berth
from src.models.coach import Coach
from src.models.route import Route
from src.models.station import Station
from src.models.train import Train

TRAIN_NAME = "Express Train"

STATIONS = [
    "Station A",
    "Station B",
    "Station C",
    "Station D",
    "Station E",
    "Station F",
    "Station G",
    "Station H",
    "Station I",
    "Station J",
    "Station K",
    "Station L",
]

CLASSES = ["SL", "3A", "2A"]

QUOTAS = [
    "GENERAL",
    "LADIES",
    "SENIOR",
    "TATKAL",
]

VALID_BERTH_TYPES = {
    "LOWER",
    "MIDDLE",
    "UPPER",
    "SIDE_LOWER",
    "SIDE_UPPER",
}

DEFAULT_POLICY_CONFIG: Dict[str, Any] = {
    "rac_percentage": 0.10,
    "wl_percentage": 0.30,
    "capacity_rounding": "ceil",
    "fare_rounding": "2_decimal",
    "tatkal_open_days_before": 1,
    "tatkal_premium_rate": 0.30,
    "chart_hours_before": 4,
    "rac_wl_cancellation_cutoff_minutes": 30,
    "rac_wl_cancellation_deduction": 60.0,
}


class TrainConfigError(ValueError):
    """Raised when a train JSON configuration is missing or malformed."""


def load_train_from_json(
    file_path: Union[str, Path],
    expected_station_count: Optional[int] = 12,
) -> Train:
    path = Path(file_path)
    if not path.exists():
        raise TrainConfigError(f"Train configuration file not found: {path}")

    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise TrainConfigError(f"Invalid JSON in train configuration: {exc}") from exc

    return load_train_from_dict(raw, expected_station_count=expected_station_count)


def load_train_from_dict(
    data: Dict[str, Any],
    expected_station_count: Optional[int] = 12,
) -> Train:
    if not isinstance(data, dict):
        raise TrainConfigError("Train configuration must be a JSON object")

    required_fields = [
        "train_id",
        "train_name",
        "departure_datetime",
        "stations",
        "classes",
        "coaches",
        "fare_rates",
        "quotas",
    ]
    for field_name in required_fields:
        if field_name not in data or data[field_name] in (None, ""):
            raise TrainConfigError(f"Missing required configuration field: {field_name}")

    train_id = str(data["train_id"]).strip()
    train_name = str(data["train_name"]).strip()
    if not train_id or not train_name:
        raise TrainConfigError("train_id and train_name must be non-empty")

    try:
        departure_datetime = datetime.fromisoformat(str(data["departure_datetime"]))
    except ValueError as exc:
        raise TrainConfigError(f"Invalid departure_datetime: {exc}") from exc

    classes = _validate_classes(data["classes"])
    stations = _validate_stations(data["stations"], expected_station_count)
    fare_rates = _validate_fare_rates(data["fare_rates"], classes)
    coaches = _validate_coaches(data["coaches"], classes)
    quotas = _validate_quotas(data["quotas"], classes, coaches)

    policy = dict(DEFAULT_POLICY_CONFIG)
    if "policy" in data and data["policy"] is not None:
        if not isinstance(data["policy"], dict):
            raise TrainConfigError("policy must be an object")
        policy.update(data["policy"])

    return Train(
        train_id=train_id,
        train_name=train_name,
        route=Route(stations=stations),
        coaches=coaches,
        departure_datetime=departure_datetime,
        classes=classes,
        quota_config=quotas,
        fare_config=fare_rates,
        policy_config=policy,
    )


def _validate_classes(raw_classes: Any) -> List[str]:
    if not isinstance(raw_classes, list) or not raw_classes:
        raise TrainConfigError("classes must be a non-empty list")

    classes: List[str] = []
    seen = set()
    for item in raw_classes:
        code = str(item).strip().upper()
        if code not in CLASSES:
            raise TrainConfigError(f"Invalid class code: {item}")
        if code in seen:
            raise TrainConfigError(f"Duplicate class code: {code}")
        seen.add(code)
        classes.append(code)
    return classes


def _validate_stations(
    raw_stations: Any,
    expected_station_count: Optional[int],
) -> List[Station]:
    if not isinstance(raw_stations, list) or len(raw_stations) < 2:
        raise TrainConfigError("stations must be a list with at least 2 stations")

    if expected_station_count is not None and len(raw_stations) != expected_station_count:
        raise TrainConfigError(
            f"Expected {expected_station_count} stations, got {len(raw_stations)}"
        )

    stations: List[Station] = []
    seen_ids = set()
    seen_names = set()
    seen_codes = set()
    last_distance: Optional[int] = None
    last_seq: Optional[int] = None

    for idx, item in enumerate(raw_stations, start=1):
        if not isinstance(item, dict):
            raise TrainConfigError("Each station must be an object")

        for key in ("station_id", "name", "distance_from_origin"):
            if key not in item:
                raise TrainConfigError(f"Station missing required field: {key}")

        station_id = int(item["station_id"])
        name = str(item["name"]).strip()
        station_code = str(item.get("station_code", "")).strip()
        seq = int(item.get("sequence_number", idx))
        distance = int(item["distance_from_origin"])

        if not name:
            raise TrainConfigError("Station name cannot be blank")
        if station_id in seen_ids:
            raise TrainConfigError(f"Duplicate station_id: {station_id}")
        if name in seen_names:
            raise TrainConfigError(f"Duplicate station name: {name}")
        if station_code:
            if station_code in seen_codes:
                raise TrainConfigError(f"Duplicate station_code: {station_code}")
            seen_codes.add(station_code)

        if last_seq is not None and seq <= last_seq:
            raise TrainConfigError(
                f"Invalid route order at station {name}: sequence {seq} <= {last_seq}"
            )
        if distance < 0:
            raise TrainConfigError(
                f"Negative distance_from_origin at station {name}: {distance}"
            )
        if last_distance is not None and distance <= last_distance:
            raise TrainConfigError(
                f"Invalid route distance order at station {name}: {distance} <= {last_distance}"
            )

        seen_ids.add(station_id)
        seen_names.add(name)
        last_seq = seq
        last_distance = distance

        stations.append(
            Station(
                station_id=station_id,
                name=name,
                distance_from_origin=distance,
                station_code=station_code,
                sequence_number=seq,
            )
        )

    return stations


def _validate_fare_rates(
    raw_rates: Any,
    classes: List[str],
) -> Dict[str, Dict[str, Any]]:
    if not isinstance(raw_rates, dict):
        raise TrainConfigError("fare_rates must be an object")

    validated: Dict[str, Dict[str, Any]] = {}
    for class_code in classes:
        if class_code not in raw_rates:
            raise TrainConfigError(f"Missing fare rate configuration for class: {class_code}")

        entry = raw_rates[class_code]
        if not isinstance(entry, dict):
            raise TrainConfigError(f"Fare rate for class {class_code} must be an object")

        if "rate_per_km" not in entry:
            raise TrainConfigError(f"Missing rate_per_km for class {class_code}")

        rate_per_km = float(entry["rate_per_km"])
        if rate_per_km <= 0:
            raise TrainConfigError(f"rate_per_km must be positive for {class_code}")

        reservation_fee = float(entry.get("reservation_fee", 0.0))
        min_distance = int(entry.get("minimum_chargeable_distance", 0))
        gst_rate = float(entry.get("gst_rate", 0.0))
        min_deduction = float(entry.get("minimum_cancellation_deduction", 0.0))

        if reservation_fee < 0 or min_distance < 0 or gst_rate < 0 or min_deduction < 0:
            raise TrainConfigError(f"Negative fare parameter in class {class_code}")

        validated[class_code] = {
            "rate_per_km": rate_per_km,
            "reservation_fee": reservation_fee,
            "is_ac": bool(entry.get("is_ac", class_code in ("3A", "2A"))),
            "minimum_chargeable_distance": min_distance,
            "gst_rate": gst_rate,
            "minimum_cancellation_deduction": min_deduction,
        }

    return validated


def _validate_coaches(raw_coaches: Any, classes: List[str]) -> List[Coach]:
    if not isinstance(raw_coaches, list) or not raw_coaches:
        raise TrainConfigError("coaches must be a non-empty list")

    coaches: List[Coach] = []
    seen_coach_ids = set()
    seen_berth_ids = set()

    for idx, item in enumerate(raw_coaches, start=1):
        if not isinstance(item, dict):
            raise TrainConfigError("Each coach must be an object")

        coach_id = str(item.get("coach_id", "")).strip()
        class_type = str(item.get("class_type", "")).strip().upper()
        raw_berths = item.get("berths")

        if not coach_id:
            raise TrainConfigError("Coach missing coach_id")
        if coach_id in seen_coach_ids:
            raise TrainConfigError(f"Duplicate coach_id: {coach_id}")
        if class_type not in classes:
            raise TrainConfigError(f"Invalid or undeclared class_type in coach {coach_id}: {class_type}")
        if not isinstance(raw_berths, list) or not raw_berths:
            raise TrainConfigError(f"Coach {coach_id} must have a non-empty berths list")

        seen_coach_ids.add(coach_id)
        berths: List[Berth] = []
        seen_berth_numbers = set()

        for b_idx, b in enumerate(raw_berths, start=1):
            if not isinstance(b, dict):
                raise TrainConfigError(f"Berth in coach {coach_id} must be an object")
            if "berth_id" not in b or "berth_type" not in b:
                raise TrainConfigError(f"Berth in coach {coach_id} missing berth_id or berth_type")

            berth_id = int(b["berth_id"])
            berth_number = int(b.get("berth_number", b_idx))
            berth_type = str(b["berth_type"]).strip().upper()

            if berth_id in seen_berth_ids:
                raise TrainConfigError(f"Duplicate berth_id: {berth_id}")
            if berth_number in seen_berth_numbers:
                raise TrainConfigError(f"Duplicate berth_number {berth_number} in coach {coach_id}")
            if berth_type not in VALID_BERTH_TYPES:
                raise TrainConfigError(f"Invalid berth_type: {berth_type}")

            seen_berth_ids.add(berth_id)
            seen_berth_numbers.add(berth_number)
            berths.append(
                Berth(
                    berth_id=berth_id,
                    coach_id=coach_id,
                    berth_type=berth_type,
                    class_type=class_type,
                    berth_number=berth_number,
                )
            )

        coaches.append(
            Coach(
                coach_id=coach_id,
                class_type=class_type,
                berths=berths,
                sequence_number=int(item.get("sequence_number", idx)),
            )
        )

    return coaches


def _validate_quotas(
    raw_quotas: Any,
    classes: List[str],
    coaches: List[Coach],
) -> Dict[str, Dict[str, int]]:
    if not isinstance(raw_quotas, dict):
        raise TrainConfigError("quotas must be an object")

    berths_per_class: Dict[str, int] = {c: 0 for c in classes}
    for coach in coaches:
        berths_per_class[coach.class_type] += len(coach.berths)

    validated: Dict[str, Dict[str, int]] = {}
    for class_code in classes:
        if class_code not in raw_quotas:
            raise TrainConfigError(f"Missing quota configuration for class: {class_code}")

        class_quotas = raw_quotas[class_code]
        if not isinstance(class_quotas, dict):
            raise TrainConfigError(f"Quota config for class {class_code} must be an object")

        parsed: Dict[str, int] = {}
        total_quota_cap = 0
        for q_name, q_cap in class_quotas.items():
            q_upper = str(q_name).strip().upper()
            if q_upper not in QUOTAS:
                raise TrainConfigError(f"Invalid quota name in config: {q_name}")
            cap = int(q_cap)
            if cap < 0:
                raise TrainConfigError(f"Negative quota capacity for {class_code}/{q_upper}")
            parsed[q_upper] = cap
            total_quota_cap += cap

        if "GENERAL" not in parsed:
            raise TrainConfigError(f"GENERAL quota missing for class {class_code}")

        if total_quota_cap > berths_per_class[class_code]:
            raise TrainConfigError(
                f"Quota capacity sum ({total_quota_cap}) exceeds total berths ({berths_per_class[class_code]}) in class {class_code}"
            )

        for q in QUOTAS:
            parsed.setdefault(q, 0)

        validated[class_code] = parsed

    return validated
