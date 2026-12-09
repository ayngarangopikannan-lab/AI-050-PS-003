# AI-050-PS-003 — Train Reservation System with Quotas, RAC & Waitlist

Command-file-driven railway reservation engine built in **Python 3.10+** (standard library only, zero external dependencies).

> **Note:** `data/sample_train.json` and `data/sample_commands.jsonl` are sample development fixtures created for demonstration and testing; they are not official organiser-provided datasets.

---

## Key Features

- **12-station route** with inter-station distances and **11-bit segment bitmask** berth availability (`BR-01`).
- **3 classes** (`SL`, `3A`, `2A`) and **5 berth types** (`LOWER`, `MIDDLE`, `UPPER`, `SIDE_LOWER`, `SIDE_UPPER`).
- **4 quotas** (`GENERAL`, `LADIES`, `SENIOR`, `TATKAL`) with per-class capacities, eligibility checks, and `LADIES → GENERAL` conversion at chart preparation (`BR-04`–`BR-06`).
- **Group booking (1–6 passengers)** with lower-berth priority (`M ≥ 60`, `F ≥ 45`), family coach cohesion, child `< 12` adult-pairing protection, and infant `< 5` no-berth/no-fare handling (`BR-02`, `BR-03`).
- **RAC & Waitlist management** with side-lower berth sharing (2 RAC per berth, 10% limit), FIFO waitlist (30% limit), atomic overflow rejection, and deterministic segment-aware `RAC → CNF` / `WL → RAC` promotion (`BR-07`–`BR-09`).
- **Fare & Refund engine** with AC 200 km minimum distance, reservation fees (`20`/`40`/`60`), 5% AC GST, senior concessions (`40%` M / `50%` F), Tatkal `+30%` premium / zero CNF refund, slabbed CNF refunds (`75%`/`50%`/`25%`/`0%`), RAC/WL ₹60 deduction up to 30 minutes before departure, and partial cancellation fare reversion (`BR-10`–`BR-12`).
- **Chart preparation** (≥ 4 hours before departure): converts unused `LADIES` quota, upgrades eligible RAC passengers, prints coach charts and final waitlist, and automatically cancels remaining WL passengers with full refund.
- **Command-file execution (JSON Lines)** with per-line validation, error isolation, passenger-level status output, and sequence-numbered event logging.

---

## Project Structure

```text
AI-050-PS-003/
├── data/
│   ├── sample_train.json          # Sample 12-station train JSON configuration
│   ├── sample_commands.jsonl      # Sample JSON Lines command script
│   ├── sample_output.txt          # Example execution output
│   ├── sample_event_log.json      # Example sequence-numbered event log
│   └── bookings.json              # Legacy CLI persistence store
├── docs/
│   ├── project_brief.md           # Official problem statement brief
│   ├── architecture.md            # Detailed architecture & rule analysis
│   ├── design_document.md         # Consolidated design doc (ready for PDF export)
│   └── decision_log.md            # Policy & configuration assumptions (DL-01..DL-14)
├── src/
│   ├── main.py                    # Main CLI & command-file entry point
│   ├── algorithms/
│   │   └── segment_availability.py
│   ├── commands/
│   │   ├── command_parser.py      # JSONL parser & argument validator
│   │   ├── command_runner.py      # Deterministic command executor & formatter
│   │   └── cli.py                 # Optional legacy interactive menu
│   ├── config/
│   │   └── train_config.py        # JSON loader & strict train validator
│   ├── models/                    # Domain dataclasses & enums
│   ├── repositories/              # JSON persistence helper
│   └── services/                  # Business & application services
└── tests/                         # Unit, config, command-file, & edge-case tests
```

---

## Quick Start & 5-Minute Demo Instructions

### Prerequisites
- Python **3.10+** (no third-party packages required; `requirements.txt` has no external runtime dependencies).

### 1. Run the Test Suite
```powershell
python -m unittest discover -s tests -v
```

#### Test Coverage Summary (93 Tests)
- **Original unit suite (42 tests):** Models, segment bitmask & service, berth allocation, booking, cancellation, chart preparation, fare, refund, quota, RAC, waitlist, promotion.
- **Train JSON config validation (`tests/test_train_config.py`, 11 tests):** Missing/malformed JSON, duplicate station/coach/berth IDs, invalid route ordering, invalid class/berth types, missing fare rates, invalid quota capacities.
- **Command parser, runner & event-log consistency (`tests/test_command_parser_and_runner.py`, 7 tests):** Valid/invalid JSONL parsing, skipping blank/comment lines, error isolation without state corruption, duplicate booking/passenger IDs, invalid route/last-station commands, deterministic reproducibility, CLI output/log export, and full event-log-to-chart reconciliation (`BOOKING`, `CANCELLATION`, `RAC_PROMOTION`, `WL_PROMOTION`, `AUTO_WL_CANCELLATION`, `QUOTA_CONVERSION`, `CHART_PREPARATION`).
- **Core & extended edge cases (`tests/test_edge_cases.py` + `tests/test_edge_cases_extended.py`, 33 tests):**
  - `BR-01`: Segment bitmask boundaries, `A→B`/`B→C` non-overlapping reuse, overlapping rejection, same-station/reverse/last-station rejection.
  - `BR-02`: Lower-berth priority (`M ≥ 60`, `F ≥ 45`), priority over non-qualifying requests, best-effort fallback when lower berths are full.
  - `BR-03`: Family coach cohesion, child `< 12` adult (`≥ 18`) requirement, never splitting child `< 12` across coaches, infant `< 5` ticket-confirmed (`CNF`) without berth/fare/capacity consumption (`DL-14`).
  - `BR-04` & `BR-05`: `LADIES` female-only validation & chart conversion to `GENERAL`; `SENIOR` `60M`/`58F` eligibility and `40%`/`50%` gender concessions.
  - `BR-06`: `TATKAL` exact opening timestamp boundary, `+30%` premium, zero senior concession, zero CNF refund.
  - `BR-07`–`BR-09`: RAC side-lower sharing, 3rd passenger blocked from full RAC pair, 10%/30% `ceil`/`floor` capacity rounding, atomic WL overflow rollback, deterministic `RAC→CNF` and `WL→RAC` skipping incompatible segments, RAC pair cancellation.
  - `BR-10`–`BR-12`: All refund slabs (`75%`/`50%`/`25%`/`0%` at `48h`/`12h`/`4h`/post-chart), non-negative refund floor, RAC/WL 30-minute cutoff, partial `SENIOR` cancellation reverting remaining passengers to `GENERAL` when last senior cancels.

### 2. Run End-to-End Command-File Execution
```bash
python -m src.main --train data/sample_train.json --commands data/sample_commands.jsonl
```

To also save the formatted output and sequence-numbered event log:
```bash
python -m src.main --train data/sample_train.json --commands data/sample_commands.jsonl --output data/sample_output.txt --log data/sample_event_log.json
```

### 3. Optional Legacy Interactive Menu
```bash
python -m src.main --interactive
```

---

## Command-File Syntax (`.jsonl`)

Each non-empty, non-`#` line in the command file is one JSON object:

1. **`BOOK`**:
   ```json
   {"command": "BOOK", "booking_id": "BK001", "class_type": "SL", "source": "Station A", "destination": "Station D", "quota": "GENERAL", "timestamp": "2026-12-10T09:00:00", "passengers": [{"passenger_id": 101, "name": "Ramesh", "age": 64, "gender": "Male", "berth_preference": "NO_PREFERENCE"}]}
   ```
2. **`CANCEL`** (omit `passenger_ids` for full booking cancellation; pass a list for partial cancellation):
   ```json
   {"command": "CANCEL", "booking_id": "BK008", "passenger_ids": [301], "timestamp": "2026-12-12T10:00:00"}
   ```
3. **`PREPARE_CHART`**:
   ```json
   {"command": "PREPARE_CHART", "timestamp": "2026-12-15T06:30:00"}
   ```
4. **`STATUS`** (optional; omit `booking_id` for all bookings):
   ```json
   {"command": "STATUS", "booking_id": "BK001"}
   ```

Invalid JSON lines or rejected commands are reported with `[CMD #N | Line L] ERROR/FAILED` without stopping subsequent commands.

---

## Segment Availability Bitmask & Complexity

For a 12-station route ($11$ inter-station segments), each `Berth` stores an 11-bit `occupancy_mask` (plus two `rac_slot_masks` on `SIDE_LOWER` berths):

- Journey `[start, end)` mask: `((1 << (end - start)) - 1) << start`
- Availability check: `(occupancy_mask & mask) == 0` — **$O(1)$**
- Reserve / Release: `occupancy_mask |= mask` / `occupancy_mask &= ~mask` — **$O(1)$**
- Scanning $B$ berths in a class for $P \le 6$ passengers: **$O(P \cdot B)$**

---

## Documentation Index

- [docs/project_brief.md](docs/project_brief.md) — Official PS-003 problem statement.
- [docs/architecture.md](docs/architecture.md) — Complete system architecture and rule breakdown.
- [docs/design_document.md](docs/design_document.md) — Design document formatted for PDF export.
- [docs/decision_log.md](docs/decision_log.md) — Explicit log of policy decisions and implementation assumptions (`DL-01`–`DL-14`).

---

## Module Ownership

| Module | Owner | Scope |
|---|---|---|
| `src/config/`, `src/models/` | Member 1 (TBD) | Train JSON validation & domain models |
| `src/algorithms/`, `src/services/segment_service.py`, `src/services/berth_allocation_service.py` | Member 2 (TBD) | Bitmask availability & family/priority berth allocation |
| `src/services/quota_service.py`, `src/services/fare_service.py`, `src/services/refund_service.py` | Member 3 (TBD) | Quota rules, fare breakdown, cancellation refund policy |
| `src/services/rac_service.py`, `src/services/waitlist_service.py`, `src/services/promotion_service.py` | Member 4 (TBD) | RAC sharing, FIFO waitlist, segment-aware promotions |
| `src/services/booking_service.py`, `src/services/cancellation_service.py`, `src/services/chart_service.py`, `src/services/event_log_service.py` | Member 5 (TBD) | Transaction orchestration, partial cancellation, chart & event log |
| `src/commands/`, `tests/` | Member 6 (TBD) | JSONL command parser/runner, CLI, unit & edge-case tests |

## Final Validation

The current saved implementation passes all **93 discovered tests** with Python's `unittest` runner. This includes the original service/model tests, train-config validation, command-file and event-log consistency tests, and the core plus extended edge-case suites. The sample command file also completes successfully, including invalid-JSON error isolation, quota conversion, RAC/WL promotion, and automatic cancellation of the remaining waitlist at chart preparation.
