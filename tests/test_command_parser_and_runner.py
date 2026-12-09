import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest

from src.commands.command_parser import CommandParseError, CommandParser
from src.commands.command_runner import CommandRunner
from src.config.train_config import load_train_from_json
from src.main import main as cli_main


class TestCommandParserAndRunner(unittest.TestCase):

    def setUp(self):
        self.train = load_train_from_json("data/sample_train.json")
        self.parser = CommandParser()

    def test_parse_valid_book_cancel_chart(self):
        lines = [
            json.dumps({
                "command": "BOOK",
                "booking_id": "B1",
                "class_type": "SL",
                "source": "Station A",
                "destination": "Station C",
                "quota": "GENERAL",
                "timestamp": "2026-12-10T10:00:00",
                "passengers": [
                    {"passenger_id": 1, "name": "Ravi", "age": 30, "gender": "Male"}
                ],
            }),
            json.dumps({
                "command": "CANCEL",
                "booking_id": "B1",
                "passenger_ids": [1],
                "timestamp": "2026-12-11T10:00:00",
            }),
            json.dumps({
                "command": "PREPARE_CHART",
                "timestamp": "2026-12-15T06:30:00",
            }),
        ]
        parsed = self.parser.parse_lines(lines)
        self.assertEqual(len(parsed), 3)
        self.assertEqual(parsed[0].command_type, "BOOK")
        self.assertEqual(parsed[1].command_type, "CANCEL")
        self.assertEqual(parsed[2].command_type, "PREPARE_CHART")

    def test_parse_invalid_commands_captured_per_line(self):
        lines = [
            "{not valid json}",
            json.dumps({"command": "UNKNOWN_CMD"}),
            json.dumps({"command": "BOOK", "booking_id": "B1"}),
            json.dumps({
                "command": "BOOK",
                "booking_id": "B2",
                "class_type": "SL",
                "source": "Station A",
                "destination": "Station B",
                "quota": "GENERAL",
                "passengers": [{"passenger_id": "abc", "name": "A", "age": 20, "gender": "Male"}],
            }),
        ]
        parsed = self.parser.parse_lines(lines)
        self.assertEqual(len(parsed), 4)
        for item in parsed:
            self.assertIsInstance(item, dict)
            self.assertIn("parse_error", item)

    def test_runner_continues_after_invalid_commands_and_logs_events(self):
        lines = [
            "{malformed json",
            json.dumps({
                "command": "BOOK",
                "booking_id": "B_BAD",
                "class_type": "SL",
                "source": "Station Z",
                "destination": "Station B",
                "quota": "GENERAL",
                "timestamp": "2026-12-10T10:00:00",
                "passengers": [{"passenger_id": 1, "name": "Test", "age": 25, "gender": "Male"}],
            }),
            json.dumps({
                "command": "BOOK",
                "booking_id": "B_OK",
                "class_type": "SL",
                "source": "Station A",
                "destination": "Station D",
                "quota": "GENERAL",
                "timestamp": "2026-12-10T10:05:00",
                "passengers": [{"passenger_id": 2, "name": "Asha", "age": 28, "gender": "Female"}],
            }),
            json.dumps({
                "command": "PREPARE_CHART",
                "timestamp": "2026-12-15T06:30:00",
            }),
        ]
        runner = CommandRunner(train=self.train)
        report = runner.run_lines(lines)

        self.assertEqual(report.total_commands, 4)
        self.assertEqual(report.succeeded, 2)
        self.assertEqual(report.failed, 2)
        self.assertIn("BOOK B_OK", report.formatted_output)
        self.assertIn("PREPARE_CHART", report.formatted_output)

        seq_nums = [e["sequence_number"] for e in report.event_log]
        self.assertEqual(seq_nums, list(range(1, len(seq_nums) + 1)))

    def test_end_to_end_sample_files_reproducible(self):
        runner1 = CommandRunner(train=load_train_from_json("data/sample_train.json"))
        report1 = runner1.run_file("data/sample_commands.jsonl")

        runner2 = CommandRunner(train=load_train_from_json("data/sample_train.json"))
        report2 = runner2.run_file("data/sample_commands.jsonl")

        self.assertEqual(report1.formatted_output, report2.formatted_output)
        self.assertEqual(report1.event_log, report2.event_log)

    def test_cli_main_writes_output_and_log(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            out_file = Path(tmpdir) / "out.txt"
            log_file = Path(tmpdir) / "log.json"
            with contextlib.redirect_stdout(io.StringIO()):
                exit_code = cli_main([
                    "--train", "data/sample_train.json",
                    "--commands", "data/sample_commands.jsonl",
                    "--output", str(out_file),
                    "--log", str(log_file),
                ])
            self.assertEqual(exit_code, 0)
            self.assertTrue(out_file.exists())
            self.assertTrue(log_file.exists())
            log_data = json.loads(log_file.read_text(encoding="utf-8"))
            self.assertGreater(len(log_data), 0)

    def test_blank_and_comment_lines_skipped_and_state_uncorrupted_on_errors(self):
        lines = [
            "",
            "   ",
            "# comment line should be ignored",
            json.dumps({
                "command": "BOOK",
                "booking_id": "B1",
                "class_type": "SL",
                "source": "Station A",
                "destination": "Station D",
                "quota": "GENERAL",
                "timestamp": "2026-12-10T10:00:00",
                "passengers": [{"passenger_id": 1, "name": "Ravi", "age": 30, "gender": "Male"}],
            }),
            "{broken json line",
            # Duplicate booking_id
            json.dumps({
                "command": "BOOK",
                "booking_id": "B1",
                "class_type": "SL",
                "source": "Station A",
                "destination": "Station D",
                "quota": "GENERAL",
                "timestamp": "2026-12-10T10:05:00",
                "passengers": [{"passenger_id": 2, "name": "Kiran", "age": 28, "gender": "Male"}],
            }),
            # Duplicate passenger_id across bookings
            json.dumps({
                "command": "BOOK",
                "booking_id": "B2",
                "class_type": "SL",
                "source": "Station A",
                "destination": "Station D",
                "quota": "GENERAL",
                "timestamp": "2026-12-10T10:10:00",
                "passengers": [{"passenger_id": 1, "name": "Clone", "age": 28, "gender": "Male"}],
            }),
            # Invalid station order (reverse) & booking from last station
            json.dumps({
                "command": "BOOK",
                "booking_id": "B3",
                "class_type": "SL",
                "source": "Station D",
                "destination": "Station B",
                "quota": "GENERAL",
                "timestamp": "2026-12-10T10:15:00",
                "passengers": [{"passenger_id": 3, "name": "Rev", "age": 25, "gender": "Male"}],
            }),
            json.dumps({
                "command": "BOOK",
                "booking_id": "B4",
                "class_type": "SL",
                "source": "Station L",
                "destination": "Station L",
                "quota": "GENERAL",
                "timestamp": "2026-12-10T10:20:00",
                "passengers": [{"passenger_id": 4, "name": "Last", "age": 25, "gender": "Male"}],
            }),
            # Subsequent valid booking still succeeds
            json.dumps({
                "command": "BOOK",
                "booking_id": "B5",
                "class_type": "SL",
                "source": "Station D",
                "destination": "Station G",
                "quota": "GENERAL",
                "timestamp": "2026-12-10T10:25:00",
                "passengers": [{"passenger_id": 5, "name": "Meena", "age": 27, "gender": "Female"}],
            }),
        ]
        runner = CommandRunner(train=self.train)
        report = runner.run_lines(lines)

        self.assertEqual(report.total_commands, 7)
        self.assertEqual(report.succeeded, 2)
        self.assertEqual(report.failed, 5)
        self.assertEqual(
            [b.booking_id for b in runner.booking_service.bookings],
            ["B1", "B5"],
        )
        # B1 and B5 are non-overlapping (A->D and D->G), so state stayed uncorrupted and reused berth 1
        r_b1 = runner.booking_service.reservations["B1"][0]
        r_b5 = runner.booking_service.reservations["B5"][0]
        self.assertEqual(r_b1.berth_id, r_b5.berth_id)

    def test_sample_event_log_transitions_and_final_chart_consistency(self):
        train = load_train_from_json("data/sample_train.json")
        runner = CommandRunner(train=train)
        report = runner.run_file("data/sample_commands.jsonl")

        events = report.event_log
        event_types = {e["event_type"] for e in events}
        self.assertEqual(
            event_types,
            {
                "BOOKING",
                "CANCELLATION",
                "RAC_PROMOTION",
                "WL_PROMOTION",
                "AUTO_WL_CANCELLATION",
                "QUOTA_CONVERSION",
                "CHART_PREPARATION",
            },
        )

        # Verify monotonic sequence numbers
        self.assertEqual(
            [e["sequence_number"] for e in events],
            list(range(1, len(events) + 1)),
        )

        # Helper to extract status transition chain for a passenger_id
        def transitions_for(pid):
            return [
                (e["event_type"], e["old_status"], e["new_status"])
                for e in events
                if e["passenger_id"] == pid
            ]

        # Passenger 117 (Vinay): null -> WL -> RAC -> CNF
        self.assertEqual(
            transitions_for(117),
            [
                ("BOOKING", None, "WL"),
                ("WL_PROMOTION", "WL", "RAC"),
                ("RAC_PROMOTION", "RAC", "CNF"),
            ],
        )
        # Passenger 115 (Sanjay): null -> RAC -> CNF
        self.assertEqual(
            transitions_for(115),
            [
                ("BOOKING", None, "RAC"),
                ("RAC_PROMOTION", "RAC", "CNF"),
            ],
        )
        # Passengers 118 and 119: null -> WL -> RAC
        self.assertEqual(
            transitions_for(118),
            [("BOOKING", None, "WL"), ("WL_PROMOTION", "WL", "RAC")],
        )
        self.assertEqual(
            transitions_for(119),
            [("BOOKING", None, "WL"), ("WL_PROMOTION", "WL", "RAC")],
        )
        # Passenger 120 (Harish): null -> WL -> CANCELLED (auto-cancelled at chart prep)
        self.assertEqual(
            transitions_for(120),
            [("BOOKING", None, "WL"), ("AUTO_WL_CANCELLATION", "WL", "CANCELLED")],
        )

        # Reconcile final event status of every passenger against final reservations and finalized chart
        last_status_by_pid = {}
        for e in events:
            if e["passenger_id"] is not None and e["new_status"] is not None:
                last_status_by_pid[e["passenger_id"]] = e["new_status"]

        chart = runner.booking_service.final_chart
        self.assertIsNotNone(chart)
        self.assertTrue(chart.is_finalized)
        self.assertEqual(chart.final_waitlist, [])

        chart_occupants = {}
        for coach_berths in chart.coach_charts.values():
            for berth_entry in coach_berths:
                for occ in berth_entry["occupants"]:
                    chart_occupants[occ["passenger_id"]] = (
                        occ["status"],
                        berth_entry["berth_id"],
                    )

        for res in runner.booking_service.reservation_lookup.values():
            pid = res.passenger.passenger_id
            self.assertEqual(res.status, last_status_by_pid[pid])
            if res.status in ("CNF", "RAC") and not res.is_infant:
                self.assertIn(pid, chart_occupants)
                self.assertEqual(chart_occupants[pid][0], res.status)
                self.assertEqual(chart_occupants[pid][1], res.berth_id)
            else:
                self.assertNotIn(pid, chart_occupants)



if __name__ == "__main__":
    unittest.main()
