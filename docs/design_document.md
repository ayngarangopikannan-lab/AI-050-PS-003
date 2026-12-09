# PS-003: Train Reservation with Quotas, RAC and Waitlist — Design Document

> **Note:** Suitable for PDF export. Sample train rates and minimum deductions in `data/sample_train.json` are for development demonstration only and are not official organiser-provided data.

---

## 1. System Overview & Architecture

The system is a **command-file-driven reservation engine** written in **Python 3.10+** using only the Python standard library. It models one train operating on a fixed 12-station route across `SL`, `3A`, and `2A` classes, supporting `GENERAL`, `LADIES`, `SENIOR`, and `TATKAL` quotas, `CNF`/`RAC`/`WL` allocation, partial and full cancellations, deterministic promotions, fare/refund calculation, and chart preparation.

```text
Train JSON Config ──▶ TrainConfigLoader & Validator ──▶ Train Domain Aggregate
                                                               │
Command File (.jsonl) ──▶ CommandParser ──▶ CommandRunner ─────▼
                                                  │
                 ┌────────────────────────────────┼────────────────────────────┐
                 ▼                                ▼                            ▼
          BookingService                 CancellationService             ChartService
        ├── QuotaService               ├── RefundService             ├── LADIES→GENERAL
        ├── BerthAllocationService     ├── FareService (recalc)      ├── RAC→CNF upgrade
        ├── RACService                 └── PromotionService          └── Auto WL cancel
        ├── WaitlistService                   ▲
        └── FareService                       │
                 │                            │
                 └──────────┬─────────────────┘
                            ▼
                SegmentService & Bitmask Engine
                EventLogService (Sequence-Numbered)
                Deterministic Output & Chart Formatter
```

### Package Layout

- `src/config/train_config.py` — JSON loader and strict schema/domain validator (`TrainConfigError`).
- `src/models/` — Domain entities (`Train`, `Route`, `Station`, `Coach`, `Berth`, `Passenger`, `Booking`, `PassengerReservation`, `RACAllocation`, `WaitlistEntry`, `FareBreakdown`, `CancellationRecord`, `Chart`, `EventLogEntry`).
- `src/algorithms/segment_availability.py` — 11-bit segment bitmask primitives.
- `src/services/` — Business rules and application services (`BookingService`, `CancellationService`, `PromotionService`, `ChartService`, `BerthAllocationService`, `RACService`, `WaitlistService`, `QuotaService`, `FareService`, `RefundService`, `SegmentService`, `EventLogService`).
- `src/commands/` — `CommandParser`, `CommandRunner`, `ExecutionReport`, plus optional interactive CLI (`cli.py`, `booking_command.py`, `cancellation_command.py`, `chart_command.py`).
- `src/repositories/booking_repository.py` — JSON persistence adapter for optional standalone CLI mode.
- `src/main.py` — Main entry point supporting `--train`, `--commands`, `--output`, `--log`, and `--interactive`.

---

## 2. Segment Availability Algorithm & Complexity

A route with $S = 12$ stations has $S - 1 = 11$ inter-station segments:

- Segment $0$: Station $1 \rightarrow$ Station $2$
- Segment $1$: Station $2 \rightarrow$ Station $3$
- ...
- Segment $10$: Station $11 \rightarrow$ Station $12$

Each `Berth` stores an integer `occupancy_mask` for confirmed occupancy and `rac_slot_masks: [int, int]` for up to two shared RAC passengers on `SIDE_LOWER` berths.

For a journey from station index `start` to `end` ($0 \le \text{start} < \text{end} \le 11$):

1. **Mask construction:**
   $$\text{mask} = ((1 \ll (\text{end} - \text{start})) - 1) \ll \text{start}$$
2. **Availability check:** `occupancy_mask & mask == 0`
3. **Allocation:** `occupancy_mask |= mask`
4. **Release:** `occupancy_mask &= ~mask`

Non-overlapping journeys such as `Station A → Station B` (bit `0`) and `Station B → Station C` (bit `1`) have zero bitwise intersection and reuse the same physical berth safely.

### Time & Space Complexity

Let $B$ be the number of berths in a class and $P \le 6$ be the passengers in a booking:

- Segment mask creation, availability check, reserve, and release: **$O(1)$** per berth.
- Finding a berth for one passenger: **$O(B)$**.
- Group allocation for a booking of $P$ passengers (with single-coach preference): **$O(P \cdot B)$**.
- Space per berth: **$O(1)$** (three Python integers: `occupancy_mask` and two RAC slot masks).

---

## 3. Business Rules Implementation Matrix

| Rule | Summary | Implementation Location |
|---|---|---|
| **BR-01** | Segment availability & non-overlapping reuse | `src/algorithms/segment_availability.py`, `SegmentService`, `Route.get_segment_range` |
| **BR-02** | Lower berth priority (`M >= 60`, `F >= 45`), best-effort preference | `Passenger.has_lower_berth_priority`, `BerthAllocationService.allocate_group_berths` |
| **BR-03** | Family coach cohesion & never separate child `< 12` from adult | `BerthAllocationService.allocate_group_berths`, `BookingService._validate_passengers` |
| **BR-04** | `LADIES` all-female & unused conversion to `GENERAL` at chart | `QuotaService.validate_quota`, `QuotaService.convert_all_unused_ladies_to_general` |
| **BR-05** | `SENIOR` eligibility (`M >= 60`, `F >= 58`) & `40%`/`50%` concession | `QuotaService.validate_quota`, `FareService.calculate_fare_breakdown` |
| **BR-06** | `TATKAL` 1-day open window, `+30%` premium, no concession, 0 refund CNF | `QuotaService.validate_tatkal_timing`, `FareService`, `RefundService` |
| **BR-07** | `RAC` 2 passengers per `SIDE_LOWER`, `10%` class limit, chart upgrade | `RACService`, `PromotionService.promote_rac_to_cnf`, `ChartService.finalize_train_chart` |
| **BR-08** | `WL` `30%` limit, reject overflow, auto-cancel with full refund at chart | `WaitlistService`, `BookingService.book_ticket`, `ChartService.finalize_train_chart` |
| **BR-09** | Deterministic `RAC -> CNF` then `WL -> RAC` skipping incompatible segments | `PromotionService.run_promotion_cycle` |
| **BR-10** | Distance fare, 200 km AC min, SL/3A/2A fees (`20`/`40`/`60`), 5% AC GST, `<5` free (`CNF` ticket without berth, `DL-14`) | `FareService.calculate_fare_breakdown`, `BookingService.book_ticket` |
| **BR-11** | Confirmed `75%`/`50%`/`25%`/`0%` slabs, min deduction, RAC/WL Rs 60 up to 30m | `RefundService.calculate_refund` |
| **BR-12** | Partial cancellation fare & `SENIOR -> GENERAL` concession reversion | `CancellationService.cancel_booking` |

---

## 4. Command-File Syntax (JSON Lines)

Each non-empty, non-`#` line in a `.jsonl` command file is a JSON object:

- **BOOK**: `{"command": "BOOK", "booking_id": "BK001", "class_type": "SL", "source": "Station A", "destination": "Station D", "quota": "GENERAL", "timestamp": "2026-12-10T09:00:00", "passengers": [{"passenger_id": 101, "name": "Ramesh", "age": 64, "gender": "Male", "berth_preference": "LOWER"}]}`
- **CANCEL** (full or partial): `{"command": "CANCEL", "booking_id": "BK001", "passenger_ids": [101], "timestamp": "2026-12-12T10:00:00"}` (omit `passenger_ids` for full booking cancellation)
- **PREPARE_CHART**: `{"command": "PREPARE_CHART", "timestamp": "2026-12-15T06:30:00"}`
- **STATUS**: `{"command": "STATUS", "booking_id": "BK001"}` (optional)

---

## 5. Module Ownership (Team Template)

| Module | Owner (Placeholder) | Responsibilities |
|---|---|---|
| `src/config/` & `src/models/` | Team Member 1 | JSON train schema loading/validation, domain entities, route validation |
| `src/algorithms/` & `src/services/segment_service.py` & `berth_allocation_service.py` | Team Member 2 | 11-bit segment bitmask engine, lower-berth priority, family coach allocation |
| `src/services/quota_service.py`, `fare_service.py`, `refund_service.py` | Team Member 3 | Quota rules (`GENERAL`/`LADIES`/`SENIOR`/`TATKAL`), fare & refund slabs |
| `src/services/rac_service.py`, `waitlist_service.py`, `promotion_service.py` | Team Member 4 | Side-lower RAC sharing, FIFO waitlist, segment-aware deterministic promotions |
| `src/services/booking_service.py`, `cancellation_service.py`, `chart_service.py`, `event_log_service.py` | Team Member 5 | End-to-end orchestration, partial cancellation, chart preparation, event logging |
| `src/commands/` & `tests/` | Team Member 6 | JSONL parser/runner, CLI entry point, unit & edge-case test suite |
