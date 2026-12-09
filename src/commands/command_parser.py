from dataclasses import dataclass, field
from datetime import datetime
import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

from src.models.passenger import Passenger


class CommandParseError(ValueError):
    """Raised when a command line is malformed or missing required arguments."""


@dataclass
class ParsedCommand:
    line_number: int
    command_type: str
    raw: Dict[str, Any]
    booking_id: Optional[str] = None
    class_type: Optional[str] = None
    source: Optional[str] = None
    destination: Optional[str] = None
    quota: Optional[str] = None
    passengers: List[Passenger] = field(default_factory=list)
    passenger_ids: Optional[List[int]] = None
    timestamp: Optional[datetime] = None


class CommandParser:
    """Parses and validates JSON Lines command files for the reservation engine."""

    SUPPORTED_COMMANDS = {"BOOK", "CANCEL", "PREPARE_CHART", "STATUS"}

    def parse_file(self, file_path: Union[str, Path]) -> List[Union[ParsedCommand, Dict[str, Any]]]:
        path = Path(file_path)
        if not path.exists():
            raise FileNotFoundError(f"Command file not found: {path}")

        lines = path.read_text(encoding="utf-8").splitlines()
        return self.parse_lines(lines)

    def parse_lines(
        self, lines: List[str]
    ) -> List[Union[ParsedCommand, Dict[str, Any]]]:
        results: List[Union[ParsedCommand, Dict[str, Any]]] = []
        for idx, raw_line in enumerate(lines, start=1):
            stripped = raw_line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            try:
                results.append(self.parse_line(stripped, line_number=idx))
            except CommandParseError as exc:
                results.append({
                    "line_number": idx,
                    "raw_line": stripped,
                    "parse_error": str(exc),
                })
        return results

    def parse_line(self, line: str, line_number: int = 1) -> ParsedCommand:
        try:
            data = json.loads(line)
        except json.JSONDecodeError as exc:
            raise CommandParseError(f"Line {line_number}: Invalid JSON ({exc})") from exc

        if not isinstance(data, dict):
            raise CommandParseError(f"Line {line_number}: Command must be a JSON object")

        raw_cmd = data.get("command")
        if not raw_cmd or not isinstance(raw_cmd, str):
            raise CommandParseError(f"Line {line_number}: Missing or invalid 'command' field")

        cmd_type = raw_cmd.strip().upper()
        if cmd_type not in self.SUPPORTED_COMMANDS:
            raise CommandParseError(
                f"Line {line_number}: Unsupported command '{cmd_type}'"
            )

        ts = self._parse_timestamp(data.get("timestamp"), line_number)

        if cmd_type == "BOOK":
            return self._parse_book(data, line_number, ts)
        if cmd_type == "CANCEL":
            return self._parse_cancel(data, line_number, ts)
        if cmd_type == "PREPARE_CHART":
            return ParsedCommand(
                line_number=line_number,
                command_type="PREPARE_CHART",
                raw=data,
                timestamp=ts,
            )
        if cmd_type == "STATUS":
            booking_id = data.get("booking_id")
            if booking_id is not None:
                booking_id = str(booking_id).strip()
            return ParsedCommand(
                line_number=line_number,
                command_type="STATUS",
                raw=data,
                booking_id=booking_id,
                timestamp=ts,
            )

        raise CommandParseError(f"Line {line_number}: Unsupported command '{cmd_type}'")

    @staticmethod
    def _parse_timestamp(raw_ts: Any, line_number: int) -> Optional[datetime]:
        if raw_ts is None:
            return None
        if not isinstance(raw_ts, str) or not raw_ts.strip():
            raise CommandParseError(
                f"Line {line_number}: 'timestamp' must be a non-empty ISO datetime string"
            )
        try:
            return datetime.fromisoformat(raw_ts.strip())
        except ValueError as exc:
            raise CommandParseError(
                f"Line {line_number}: Invalid ISO timestamp '{raw_ts}'"
            ) from exc

    @staticmethod
    def _require_non_empty_str(
        data: Dict[str, Any], key: str, line_number: int
    ) -> str:
        val = data.get(key)
        if not isinstance(val, str) or not val.strip():
            raise CommandParseError(
                f"Line {line_number}: Missing or empty string field '{key}'"
            )
        return val.strip()

    def _parse_book(
        self, data: Dict[str, Any], line_number: int, ts: Optional[datetime]
    ) -> ParsedCommand:
        booking_id = self._require_non_empty_str(data, "booking_id", line_number)
        class_type = self._require_non_empty_str(data, "class_type", line_number).upper()
        source = self._require_non_empty_str(data, "source", line_number)
        destination = self._require_non_empty_str(data, "destination", line_number)
        quota = self._require_non_empty_str(data, "quota", line_number).upper()

        raw_passengers = data.get("passengers")
        if not isinstance(raw_passengers, list) or not raw_passengers:
            raise CommandParseError(
                f"Line {line_number}: 'passengers' must be a non-empty list"
            )

        passengers: List[Passenger] = []
        for idx, rp in enumerate(raw_passengers, start=1):
            if not isinstance(rp, dict):
                raise CommandParseError(
                    f"Line {line_number}: Passenger #{idx} must be an object"
                )
            for req_key in ("passenger_id", "name", "age", "gender"):
                if req_key not in rp:
                    raise CommandParseError(
                        f"Line {line_number}: Passenger #{idx} missing '{req_key}'"
                    )

            try:
                pid = int(rp["passenger_id"])
                age = int(rp["age"])
            except (TypeError, ValueError) as exc:
                raise CommandParseError(
                    f"Line {line_number}: Passenger #{idx} has non-integer id or age"
                ) from exc

            if isinstance(rp["passenger_id"], bool) or isinstance(rp["age"], bool):
                raise CommandParseError(
                    f"Line {line_number}: Passenger #{idx} id/age cannot be boolean"
                )

            name = str(rp["name"]).strip()
            gender = str(rp["gender"]).strip()
            berth_pref = str(rp.get("berth_preference", "NO_PREFERENCE")).strip().upper()

            passengers.append(
                Passenger(
                    passenger_id=pid,
                    name=name,
                    age=age,
                    gender=gender,
                    berth_preference=berth_pref,
                )
            )

        return ParsedCommand(
            line_number=line_number,
            command_type="BOOK",
            raw=data,
            booking_id=booking_id,
            class_type=class_type,
            source=source,
            destination=destination,
            quota=quota,
            passengers=passengers,
            timestamp=ts,
        )

    def _parse_cancel(
        self, data: Dict[str, Any], line_number: int, ts: Optional[datetime]
    ) -> ParsedCommand:
        booking_id = self._require_non_empty_str(data, "booking_id", line_number)
        raw_pids = data.get("passenger_ids")
        passenger_ids: Optional[List[int]] = None

        if raw_pids is not None:
            if not isinstance(raw_pids, list) or not raw_pids:
                raise CommandParseError(
                    f"Line {line_number}: 'passenger_ids' when provided must be a non-empty list"
                )
            passenger_ids = []
            for pid in raw_pids:
                if isinstance(pid, bool):
                    raise CommandParseError(
                        f"Line {line_number}: passenger_id cannot be boolean"
                    )
                try:
                    passenger_ids.append(int(pid))
                except (TypeError, ValueError) as exc:
                    raise CommandParseError(
                        f"Line {line_number}: Invalid passenger_id '{pid}'"
                    ) from exc

        return ParsedCommand(
            line_number=line_number,
            command_type="CANCEL",
            raw=data,
            booking_id=booking_id,
            passenger_ids=passenger_ids,
            timestamp=ts,
        )
