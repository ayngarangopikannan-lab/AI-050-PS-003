from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

from src.commands.command_parser import CommandParser, ParsedCommand
from src.models.train import Train
from src.services.booking_service import BookingService


@dataclass
class ExecutionReport:
    train_id: str
    train_name: str
    total_commands: int
    succeeded: int
    failed: int
    command_results: List[Dict[str, Any]] = field(default_factory=list)
    event_log: List[Dict[str, Any]] = field(default_factory=list)
    formatted_output: str = ""


class CommandRunner:
    """Executes parsed reservation commands deterministically and formats output."""

    def __init__(
        self,
        train: Train,
        booking_service: Optional[BookingService] = None,
    ) -> None:
        self.train = train
        self.booking_service = booking_service or BookingService(
            train=train,
            auto_load=False,
            enforce_unique_passenger_ids=True,
        )
        self.parser = CommandParser()

    def run_file(self, command_file: Union[str, Path]) -> ExecutionReport:
        parsed_items = self.parser.parse_file(command_file)
        return self._execute_parsed_items(parsed_items)

    def run_lines(self, lines: List[str]) -> ExecutionReport:
        parsed_items = self.parser.parse_lines(lines)
        return self._execute_parsed_items(parsed_items)

    def _execute_parsed_items(
        self, parsed_items: List[Union[ParsedCommand, Dict[str, Any]]]
    ) -> ExecutionReport:
        output_lines: List[str] = [
            f"=== TRAIN RESERVATION ENGINE: {self.train.train_id} ({self.train.train_name}) ===",
            f"Departure: {self.train.departure_datetime.isoformat() if self.train.departure_datetime else 'N/A'}",
            "",
        ]
        results: List[Dict[str, Any]] = []
        succeeded = 0
        failed = 0

        for seq_idx, item in enumerate(parsed_items, start=1):
            if isinstance(item, dict) and "parse_error" in item:
                failed += 1
                err_msg = item["parse_error"]
                results.append({
                    "command_sequence": seq_idx,
                    "line_number": item["line_number"],
                    "command": "INVALID",
                    "status": "ERROR",
                    "error": err_msg,
                })
                output_lines.append(
                    f"[CMD #{seq_idx} | Line {item['line_number']}] ERROR: {err_msg}"
                )
                output_lines.append("")
                continue

            cmd: ParsedCommand = item  # type: ignore[assignment]
            try:
                cmd_result, cmd_lines = self._execute_command(seq_idx, cmd)
                succeeded += 1
                results.append(cmd_result)
                output_lines.extend(cmd_lines)
                output_lines.append("")
            except Exception as exc:
                failed += 1
                results.append({
                    "command_sequence": seq_idx,
                    "line_number": cmd.line_number,
                    "command": cmd.command_type,
                    "booking_id": cmd.booking_id,
                    "status": "ERROR",
                    "error": str(exc),
                })
                output_lines.append(
                    f"[CMD #{seq_idx} | Line {cmd.line_number}] {cmd.command_type} "
                    f"(Booking={cmd.booking_id or '-'}) FAILED: {exc}"
                )
                output_lines.append("")

        output_lines.append(
            f"=== SUMMARY: Total={len(parsed_items)}, Succeeded={succeeded}, Failed={failed}, "
            f"Events={len(self.booking_service.event_log.get_entries())} ==="
        )

        return ExecutionReport(
            train_id=self.train.train_id,
            train_name=self.train.train_name,
            total_commands=len(parsed_items),
            succeeded=succeeded,
            failed=failed,
            command_results=results,
            event_log=self.booking_service.event_log.to_dicts(),
            formatted_output="\n".join(output_lines),
        )

    def _execute_command(
        self, seq_idx: int, cmd: ParsedCommand
    ) -> tuple[Dict[str, Any], List[str]]:
        if cmd.command_type == "BOOK":
            booking, reservations = self.booking_service.book_ticket(
                booking_id=cmd.booking_id,
                passengers=cmd.passengers,
                source=cmd.source,
                destination=cmd.destination,
                quota=cmd.quota,
                class_type=cmd.class_type,
                booking_time=cmd.timestamp,
            )
            pax_rows = [self._format_reservation_dict(r) for r in reservations]
            lines = [
                f"[CMD #{seq_idx} | Line {cmd.line_number}] BOOK {booking.booking_id} | "
                f"Class={booking.class_type} | Quota={booking.quota} | "
                f"{booking.source_station} -> {booking.destination_station} | "
                f"TotalFare=Rs {booking.fare_total:.2f}"
            ]
            for r in reservations:
                lines.append("  " + self._format_passenger_line(r))

            return (
                {
                    "command_sequence": seq_idx,
                    "line_number": cmd.line_number,
                    "command": "BOOK",
                    "status": "OK",
                    "booking_id": booking.booking_id,
                    "class_type": booking.class_type,
                    "quota": booking.quota,
                    "fare_total": booking.fare_total,
                    "passengers": pax_rows,
                },
                lines,
            )

        if cmd.command_type == "CANCEL":
            cancel_res = self.booking_service.cancel_ticket(
                booking_id=cmd.booking_id,
                passenger_ids=cmd.passenger_ids,
                cancellation_time=cmd.timestamp,
            )
            lines = [
                f"[CMD #{seq_idx} | Line {cmd.line_number}] CANCEL {cancel_res['booking_id']} | "
                f"BookingStatus={cancel_res['booking_status']} | Quota={cancel_res['quota']} | "
                f"TotalRefund=Rs {cancel_res['total_refund']:.2f} | "
                f"RemainingFare=Rs {cancel_res['remaining_fare_total']:.2f}"
            ]
            if cancel_res["quota_reverted_to_general"]:
                lines.append("  Notice: Eligible senior removed; remaining passengers reverted to GENERAL fare.")
            for cp in cancel_res["cancelled_passengers"]:
                lines.append(
                    f"  Cancelled Passenger {cp['passenger_id']} ({cp['name']}): "
                    f"{cp['previous_status']} -> {cp['new_status']} | Refund=Rs {cp['refund']:.2f}"
                )
            for pp in cancel_res["promoted_passengers"]:
                lines.append(
                    f"  Promoted Passenger {pp['passenger_id']} ({pp['name']}, Booking={pp['booking_id']}): "
                    f"NewStatus={pp['new_status']}, Coach={pp['coach_id']}, Berth={pp['berth_id']}, RAC={pp['rac_number']}"
                )
            # Also print current passenger-level status for this booking
            for r in self.booking_service.reservations.get(cmd.booking_id, []):
                lines.append("  Current -> " + self._format_passenger_line(r))

            return (
                {
                    "command_sequence": seq_idx,
                    "line_number": cmd.line_number,
                    "command": "CANCEL",
                    "status": "OK",
                    **cancel_res,
                },
                lines,
            )

        if cmd.command_type == "PREPARE_CHART":
            chart = self.booking_service.prepare_chart(current_time=cmd.timestamp)
            lines = [
                f"[CMD #{seq_idx} | Line {cmd.line_number}] PREPARE_CHART | "
                f"Train={chart.train_id} | Finalized={chart.is_finalized}"
            ]
            if chart.converted_quotas:
                for cq in chart.converted_quotas:
                    lines.append(
                        f"  Quota Conversion: Class={cq['class_type']} "
                        f"{cq['from_quota']} -> {cq['to_quota']} ({cq['converted_berths']} berths)"
                    )
            if chart.auto_cancelled_waitlist:
                for awl in chart.auto_cancelled_waitlist:
                    lines.append(
                        f"  Auto-Cancelled WL: Booking={awl['booking_id']} "
                        f"Passenger={awl['passenger_id']} ({awl['name']}) | "
                        f"FullRefund=Rs {awl['refund']:.2f}"
                    )
            lines.append("  --- COACH CHART ---")
            for coach_id, berths in chart.coach_charts.items():
                lines.append(f"  Coach {coach_id}:")
                for b in berths:
                    if b["occupants"]:
                        occ_str = ", ".join(
                            f"{o['booking_id']}/P{o['passenger_id']}({o['name']},{o['status']},{o['source']}->{o['destination']})"
                            for o in b["occupants"]
                        )
                    else:
                        occ_str = "VACANT"
                    lines.append(
                        f"    Berth {b['berth_number']} (ID={b['berth_id']}, {b['berth_type']}): {occ_str}"
                    )
            lines.append(
                f"  --- FINAL WAITLIST ({len(chart.final_waitlist)} active) ---"
            )
            if not chart.final_waitlist:
                lines.append("    (Empty - all remaining WL passengers auto-cancelled with full refund)")

            return (
                {
                    "command_sequence": seq_idx,
                    "line_number": cmd.line_number,
                    "command": "PREPARE_CHART",
                    "status": "OK",
                    "train_id": chart.train_id,
                    "converted_quotas": chart.converted_quotas,
                    "auto_cancelled_waitlist": chart.auto_cancelled_waitlist,
                    "final_waitlist_count": len(chart.final_waitlist),
                },
                lines,
            )

        if cmd.command_type == "STATUS":
            if cmd.booking_id:
                if cmd.booking_id not in self.booking_service.reservations:
                    raise ValueError(f"Booking not found: {cmd.booking_id}")
                res_list = self.booking_service.reservations[cmd.booking_id]
                lines = [
                    f"[CMD #{seq_idx} | Line {cmd.line_number}] STATUS {cmd.booking_id}"
                ]
                for r in res_list:
                    lines.append("  " + self._format_passenger_line(r))
                return (
                    {
                        "command_sequence": seq_idx,
                        "line_number": cmd.line_number,
                        "command": "STATUS",
                        "status": "OK",
                        "booking_id": cmd.booking_id,
                        "passengers": [self._format_reservation_dict(r) for r in res_list],
                    },
                    lines,
                )
            lines = [
                f"[CMD #{seq_idx} | Line {cmd.line_number}] STATUS ALL "
                f"(Bookings={len(self.booking_service.bookings)})"
            ]
            for b in self.booking_service.bookings:
                lines.append(f"  Booking {b.booking_id} ({b.class_type}/{b.quota}, {b.status}):")
                for r in self.booking_service.reservations.get(b.booking_id, []):
                    lines.append("    " + self._format_passenger_line(r))
            return (
                {
                    "command_sequence": seq_idx,
                    "line_number": cmd.line_number,
                    "command": "STATUS",
                    "status": "OK",
                    "booking_count": len(self.booking_service.bookings),
                },
                lines,
            )

        raise ValueError(f"Unhandled command: {cmd.command_type}")

    @staticmethod
    def _format_reservation_dict(r) -> Dict[str, Any]:
        return {
            "passenger_id": r.passenger.passenger_id,
            "name": r.passenger.name,
            "age": r.passenger.age,
            "gender": r.passenger.gender,
            "status": r.status,
            "coach_id": r.coach_id,
            "berth_id": r.berth_id,
            "rac_number": r.rac_number,
            "waiting_number": r.waiting_number,
            "fare": r.fare,
            "refund": r.refund,
            "is_infant": r.is_infant,
        }

    @staticmethod
    def _format_passenger_line(r) -> str:
        if r.is_infant and r.status == "CNF":
            loc = "No Berth (Infant < 5)"
        elif r.status == "CNF":
            loc = f"Coach={r.coach_id}, Berth={r.berth_id}"
        elif r.status == "RAC":
            loc = f"RAC #{r.rac_number} (Coach={r.coach_id}, SideLowerBerth={r.berth_id}, Slot={r.rac_slot})"
        elif r.status == "WL":
            loc = f"WL #{r.waiting_number}"
        else:
            loc = f"Refund=Rs {r.refund:.2f}"
        return (
            f"Passenger {r.passenger.passenger_id} ({r.passenger.name}, {r.passenger.age}/{r.passenger.normalized_gender}): "
            f"Status={r.status} | {loc} | Fare=Rs {r.fare:.2f}"
        )
