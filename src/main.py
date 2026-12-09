import argparse
import json
from pathlib import Path
import sys

from src.commands.cli import run_cli
from src.commands.command_runner import CommandRunner
from src.config.train_config import TrainConfigError, load_train_from_json


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="PS-003 Train Reservation System (Command-File Driven Engine)"
    )
    parser.add_argument(
        "--train",
        default="data/sample_train.json",
        help="Path to train configuration JSON file (default: data/sample_train.json)",
    )
    parser.add_argument(
        "--commands",
        default="data/sample_commands.jsonl",
        help="Path to command JSONL file (default: data/sample_commands.jsonl)",
    )
    parser.add_argument(
        "--output",
        default=None,
        help="Optional file path to write formatted execution output",
    )
    parser.add_argument(
        "--log",
        default=None,
        help="Optional file path to write sequence-numbered event log JSON",
    )
    parser.add_argument(
        "--interactive",
        action="store_true",
        help="Launch optional interactive menu CLI instead of command-file execution",
    )

    args = parser.parse_args(argv)

    if args.interactive:
        run_cli()
        return 0

    try:
        train = load_train_from_json(args.train)
    except (TrainConfigError, ValueError) as exc:
        print(f"Configuration error: {exc}", file=sys.stderr)
        return 1

    runner = CommandRunner(train=train)
    try:
        report = runner.run_file(args.commands)
    except FileNotFoundError as exc:
        print(f"Command file error: {exc}", file=sys.stderr)
        return 1

    print(report.formatted_output)

    if args.output:
        out_path = Path(args.output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(report.formatted_output, encoding="utf-8")

    if args.log:
        log_path = Path(args.log)
        log_path.parent.mkdir(parents=True, exist_ok=True)
        log_path.write_text(json.dumps(report.event_log, indent=2), encoding="utf-8")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
