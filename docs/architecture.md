# PS-003 Train Reservation System — Complete Architecture Analysis

# 1. Complete system architecture

The system should be a command-file-driven reservation engine with no user interface.

```text
Command File
    ↓
Command Parser
    ↓
Application Services
    ├── Booking Service
    ├── Cancellation Service
    ├── Promotion Service
    ├── Fare Service
    └── Chart Service
    ↓
Domain Models and Business Rules
    ├── Train and route
    ├── Berths and coaches
    ├── Passengers and bookings
    ├── Quotas
    ├── RAC and waitlist
    └── Fare and refund policies
    ↓
Repositories / State Managers
    ├── Train configuration
    ├── Booking records
    ├── Occupancy records
    └── Event log
    ↓
Output Formatter
    ├── Booking status
    ├── Cancellation result
    ├── Promotion result
    └── Final chart
```

Recommended layers:

1. Configuration layer  
   Reads and validates train JSON.

2. Domain layer  
   Contains entities such as `Train`, `Coach`, `Berth`, `Passenger`, and `Booking`.

3. Rule layer  
   Implements the 12 business rules independently.

4. Service layer  
   Coordinates booking, cancellation, promotion, fares, and chart preparation.

5. Persistence layer  
   Stores in-memory state and writes deterministic logs and output.

6. Command layer  
   Reads commands, validates arguments, executes operations, and prints results.

7. Test layer  
   Contains tests for every rule, boundary condition, and required edge case.

## Suggested package structure

```text
reservation_system/
    config/
    domain/
    rules/
    services/
    repositories/
    algorithms/
    commands/
    output/
    logging/
tests/
docs/
```

The exact names can be chosen later after approval.

# 2. Entities and attributes

## Train

- `train_id`
- `name`
- `departure_datetime`
- `route`
- `coaches`
- `classes`
- `quota_configuration`
- `fare_configuration`

## Station

- `station_code`
- `station_name`
- `sequence_number`
- `distance_from_origin`

The sequence number is essential for segment calculations.

## Route

- Ordered list of stations
- Distance between stations
- Total route distance

A route with 12 stations has 11 inter-station segments.

## TravelSegment

Represents one section between adjacent stations.

- `segment_index`
- `from_station`
- `to_station`
- `distance`

For example:

```text
Station 1 → Station 2 = segment 0
Station 2 → Station 3 = segment 1
```

## Class

- `class_code`: `SL`, `3A`, or `2A`
- `rate_per_km`
- `reservation_fee`
- `is_ac`
- `minimum_chargeable_distance`
- `minimum_cancellation_deduction`

## Coach

- `coach_id`
- `class_code`
- `sequence_number`
- `berths`

## Berth

- `berth_id`
- `coach_id`
- `class_code`
- `berth_number`
- `berth_type`
- `supported_rac`
- `segment_occupancy`

Berth types:

- Lower
- Middle
- Upper
- Side-Lower
- Side-Upper

## Passenger

- `passenger_id`
- `name`
- `age`
- `gender`
- `is_child`
- `is_infant`
- `berth_preference`
- `concession_eligibility`

Important age rules:

- Child under 5: no berth and no fare.
- Senior man: age 60 or more.
- Senior woman: age 58 or more.
- Lower-berth priority woman: age 45 or more.

## Booking

- `booking_id`
- `created_at`
- `train_id`
- `class_code`
- `quota`
- `origin_station`
- `destination_station`
- `passengers`
- `status`
- `fare_total`
- `refund_total`
- `created_sequence`
- `cancelled_at`
- `chart_status`

Possible overall statuses:

- Confirmed
- RAC
- Waitlisted
- Partially cancelled
- Cancelled
- Chart-finalised

## PassengerReservation

A booking can contain multiple passengers, so each passenger needs an individual reservation record.

- `passenger_id`
- `booking_id`
- `status`
- `assigned_coach`
- `assigned_berth`
- `rac_position`
- `waitlist_position`
- `fare`
- `refund`
- `occupied_segments`

This is necessary because passengers in one booking may have different statuses.

## Quota

- `quota_code`
- `class_code`
- `capacity`
- `used_capacity`
- `conversion_policy`

Quota values:

- `GENERAL`
- `LADIES`
- `SENIOR`
- `TATKAL`

## RACAllocation

- `rac_position`
- `passenger_id`
- `coach_id`
- `side_lower_berth`
- `occupied_segments`
- `status`

Two RAC passengers may share one side-lower berth.

## WaitlistEntry

- `waitlist_position`
- `passenger_id`
- `booking_id`
- `class_code`
- `quota`
- `occupied_segments`
- `created_sequence`
- `status`

## FareBreakdown

- `base_fare`
- `reservation_fee`
- `quota_adjustment`
- `concession_amount`
- `tatkal_premium`
- `gst`
- `total_fare`

## CancellationRecord

- `cancellation_id`
- `booking_id`
- `passenger_ids`
- `cancelled_at`
- `hours_before_departure`
- `refund_amount`
- `deduction_amount`
- `reason`

## Chart

- `prepared_at`
- `chart_cutoff_time`
- `finalised_reservations`
- `coach_charts`
- `final_waitlist`
- `converted_quotas`

## EventLogEntry

- `event_id`
- `event_type`
- `timestamp`
- `sequence_number`
- `booking_id`
- `passenger_id`
- `old_status`
- `new_status`
- `details`

Event types:

- Booking
- Cancellation
- RAC promotion
- Waitlist promotion
- Quota conversion
- Chart preparation
- Automatic WL cancellation

# 3. Entity relationships

```text
Train
 ├── has one Route
 ├── has many Coaches
 ├── supports many Classes
 └── has many Quotas

Route
 └── contains ordered Stations

Coach
 └── contains many Berths

Berth
 └── contains occupancy for multiple TravelSegments

Booking
 ├── belongs to one Train
 ├── has one Class
 ├── uses one Quota
 └── contains one or more PassengerReservations

PassengerReservation
 ├── belongs to one Passenger
 ├── belongs to one Booking
 ├── may reference one Berth
 ├── may reference one RACAllocation
 └── may reference one WaitlistEntry

CancellationRecord
 └── belongs to one Booking and selected passengers

Chart
 └── contains final reservation and waitlist information
```

# 4. Module responsibilities

## Configuration module

- Load train JSON.
- Validate stations, coaches, berth types, classes, quotas, and fare rates.
- Reject duplicate identifiers and invalid route ordering.

## Domain module

- Define entities and value objects.
- Keep domain state consistent.
- Avoid placing command parsing or file handling here.

## Validation module

- Validate passenger count.
- Validate station order.
- Validate age, gender, quota, class, and berth preference.
- Validate cancellation timing.
- Validate chart timing.

## Segment availability module

- Convert station pairs into segment ranges.
- Check whether a berth is free for every required segment.
- Allocate and release berth occupancy.

## Berth allocation module

- Apply lower-berth priority.
- Keep families together where possible.
- Avoid separating children under 12 from adults.
- Allocate confirmed berths deterministically.

## Quota module

- Track quota capacity and usage.
- Validate LADIES and SENIOR eligibility.
- Convert unused LADIES quota at chart preparation.

## RAC module

- Track RAC capacity.
- Allocate two RAC passengers per side-lower berth.
- Promote eligible RAC passengers to confirmed status.

## Waitlist module

- Maintain FIFO waitlist order.
- Enforce the 30% limit.
- Promote passengers to RAC.
- Automatically cancel remaining waitlist passengers during chart preparation.

## Fare module

- Calculate distance.
- Apply class rates.
- Apply minimum AC distance.
- Apply reservation fees.
- Apply quota effects, concessions, Tatkal premium, and GST.
- Calculate cancellation refunds.

## Booking service

- Validate and create bookings.
- Allocate confirmed, RAC, or WL status.
- Calculate fares.
- Log the booking.

## Cancellation service

- Cancel whole or partial bookings.
- Release occupancy.
- Recalculate remaining fare and concession.
- Calculate refunds.
- Trigger promotions.
- Log the cancellation.

## Promotion service

- Promote RAC passengers to CNF.
- Promote WL passengers to RAC.
- Preserve deterministic order.
- Log every promotion.

## Chart service

- Enforce the four-hour cutoff.
- Convert unused LADIES quota.
- Finalise vacant berths.
- Promote eligible passengers.
- Automatically cancel remaining WL passengers.
- Produce coach charts and the final waitlist.

## Command module

- Read command files.
- Parse commands.
- Execute commands in file order.
- Produce reproducible output.

## Logging module

- Record every booking, cancellation, promotion, quota conversion, and automatic cancellation.
- Use sequence numbers to ensure deterministic ordering.

## Output module

- Format booking status.
- Format passenger-level status.
- Format refund information.
- Format coach charts.
- Format final waitlist.

# 5. Segment availability algorithm

A berth is not simply marked “occupied” for the entire train. It is occupied only for specific segments.

Suppose the route is:

```text
A → B → C → D → E
```

A booking from `B` to `D` occupies:

```text
B → C
C → D
```

It does not occupy:

```text
A → B
D → E
```

## Recommended representation

Because there are only 12 stations, each berth can use an 11-bit occupancy mask.

Example:

```text
Segment 0: A → B
Segment 1: B → C
Segment 2: C → D
...
Segment 10: station 11 → station 12
```

For a booking from station index `start` to `end`, create a mask containing bits:

```text
start through end - 1
```

A berth is available if:

```text
berth_occupancy_mask AND requested_mask == 0
```

After allocation:

```text
berth_occupancy_mask =
    berth_occupancy_mask OR requested_mask
```

After cancellation:

```text
berth_occupancy_mask =
    berth_occupancy_mask AND NOT requested_mask
```

## Complexity

Let `B` be the number of berths in the selected class.

- Station-to-segment conversion: `O(1)`.
- Availability check for one berth: `O(1)`.
- Searching all berths: `O(B)`.
- Allocation of `P` passengers: approximately `O(P × B)`.
- Releasing occupancy: `O(1)` per passenger.

For a general route with many stations, an interval list or segment tree could be used. For this project, bitmasks are simpler and faster.

## RAC occupancy

RAC should maintain separate capacity for side-lower berths.

Each side-lower berth can have up to two RAC passengers, subject to:

- Same class.
- Valid segment availability.
- RAC class limit.
- No conflict with a confirmed berth allocation.

# 6. Booking algorithm

1. Parse the booking command.
2. Validate:
   - Class.
   - Stations.
   - Passenger count.
   - Quota.
   - Passenger details.
   - Berth preference.
   - Booking time.
3. Convert origin and destination into station indexes.
4. Build the requested segment mask.
5. Validate the selected quota.
6. Classify passengers:
   - Infant under 5.
   - Child under 12.
   - Senior.
   - Lower-berth priority passenger.
7. Calculate fares.
8. Try confirmed allocation:
   - Prioritise lower-berth eligible passengers.
   - Keep family members in the same coach where possible.
   - Keep children under 12 with an accompanying adult.
   - Search coaches and berths in deterministic order.
9. If confirmed allocation is incomplete, try RAC.
10. If RAC is unavailable, add remaining passengers to WL.
11. Enforce WL capacity.
12. If any passenger exceeds the WL limit, reject according to the approved atomicity policy.

A key design decision is whether a multi-passenger booking is atomic. The safer policy is:

- Either allocate all requested passengers according to the permitted status flow, or reject the entire booking if the request cannot be represented consistently.

The implemented policy is documented in `docs/decision_log.md` and covered by the regression tests.

# 7. Cancellation algorithm

## Full cancellation

1. Identify the booking.
2. Confirm it is cancellable.
3. Calculate refund based on:
   - Current status.
   - Time before departure.
   - Chart status.
   - Class.
   - Tatkal status.
4. Release confirmed berth segments.
5. Release RAC occupancy or remove WL entry.
6. Mark passengers cancelled.
7. Recalculate available quota capacity.
8. Trigger promotion.
9. Log the cancellation and promotions.

## Partial cancellation

1. Identify selected passengers.
2. Validate that they belong to the booking.
3. Calculate refunds only for those passengers.
4. Release their berth or RAC segments.
5. Keep remaining passengers active.
6. Recalculate fare and concessions for remaining passengers.
7. If a SENIOR passenger was removed and no eligible senior remains:
   - Change the remaining booking to GENERAL fare.
   - Remove the senior concession.
8. Re-run family allocation checks if necessary.
9. Trigger promotion.
10. Log every affected passenger.

## Promotion algorithm

### RAC to CNF

1. Sort RAC passengers by RAC creation order.
2. For each RAC passenger:
   - Search for a vacant full berth.
   - Check all journey segments.
   - Prefer the existing coach where practical.
3. Promote the earliest passenger who fits.
4. If the earliest passenger does not fit, check the next eligible passenger.
5. Continue until no RAC passenger can be promoted.

### WL to RAC

1. Sort WL passengers by waitlist position.
2. Find an available RAC side-lower allocation.
3. Promote the earliest passenger who fits.
4. If the earliest passenger does not fit, check the next eligible passenger.
5. Continue until RAC capacity is full or no passenger fits.

The “skip if the passenger does not fit” behavior is required by BR-09.

# 8. Fare calculation algorithm

The brief defines:

```text
Fare = class rate per km × chargeable distance
```

Recommended calculation order:

1. Calculate distance:

```text
destination_distance - origin_distance
```

2. Apply the AC minimum chargeable distance of 200 km.
3. Multiply by class rate.
4. Add reservation fee:
   - SL: Rs 20
   - 3A: Rs 40
   - 2A: Rs 60
5. Apply concessions where eligible.
6. Apply Tatkal premium of 30% where applicable.
7. Apply GST of 5% to AC classes.
8. Apply child and infant rules.
9. Round using one documented currency-rounding policy.

The rate card itself must come from the train JSON because the project brief does not provide actual rates.

# 9. Refund algorithm

## Confirmed tickets

Before chart preparation:

| Time before departure | Refund |
|---|---:|
| 48 hours or more | 75% |
| 12 to less than 48 hours | 50% |
| 4 to less than 12 hours | 25% |
| Less than 4 hours | Must follow the approved interpretation of the brief |

After chart preparation:

- No refund.

The applicable minimum deduction per class must be stored in configuration because exact values are not included in the brief.

## RAC and WL

- Flat Rs 60 deduction.
- Available only up to 30 minutes before departure.

## Tatkal

- No refund for confirmed Tatkal ticket cancellation.
- Senior concession is not applied to Tatkal.

# 10. All 12 business rules and validations

## BR-01: Segment Availability

Requirement:

- A berth must be free on every segment between origin and destination.
- The same berth may be reused on non-overlapping segments.

Validations:

- Origin must occur before destination.
- Both stations must exist.
- Requested occupancy must not overlap existing occupancy.
- Zero-length journeys require an explicit policy.

## BR-02: Berth Preference

Requirement:

- Lower berth priority goes first to:
  - Passengers aged 60 or more.
  - Women aged 45 or more.
- Other passengers are processed in booking order.
- Allocation is best-effort.

Validations:

- Age must be non-negative.
- Gender must be valid.
- Preference must be a supported berth type.
- Lower priority must not override segment availability.

## BR-03: Family Allocation

Requirement:

- Keep family members in the same coach where possible.
- Never separate a child under 12 from an accompanying adult.

Validations:

- A child under 12 must have at least one accompanying adult.
- A child cannot be allocated to a different coach from the accompanying adult.
- If the rule cannot be satisfied, booking must fail or use the approved fallback policy.

## BR-04: LADIES Quota

Requirement:

- All passengers on a LADIES ticket must be female.
- Unused LADIES capacity converts to GENERAL during chart preparation.

Validations:

- Every passenger must have gender `F`.
- Mixed-gender LADIES bookings must be rejected.
- LADIES capacity must be tracked per class.
- Conversion must happen only at chart preparation.

## BR-05: SENIOR Quota

Eligibility:

- Men aged 60 or more.
- Women aged 58 or more.

Concessions:

- Men: 40%.
- Women: 50%.

Validations:

- At least one eligible senior passenger must be present.
- An ineligible passenger cannot use SENIOR quota.
- The concession must be calculated per eligible passenger.
- Removing the only eligible senior during partial cancellation changes the remaining fare to GENERAL.

## BR-06: TATKAL

Requirement:

- Opens one day before departure.
- Adds a 30% premium.
- Does not allow concessions.
- Has no refund for confirmed-ticket cancellation.

Validations:

- Booking before the opening time must fail.
- Senior concession must not be applied.
- Confirmed Tatkal cancellation must return zero refund.
- Tatkal availability must be represented separately from ordinary quota if required by the command format.

## BR-07: RAC

Requirement:

- Two RAC passengers share one side-lower berth.
- RAC capacity is 10% of berths per class.
- RAC passengers may receive full berths at chart preparation if vacancies exist.

Validations:

- Only side-lower berths can host RAC passengers.
- RAC capacity must be calculated deterministically.
- A third passenger cannot use a full RAC pair.
- Segment conflicts must be rejected.
- RAC promotion must preserve order.

The rounding method for 10% capacity should be explicitly documented, for example ceiling or floor.

## BR-08: Waitlist

Requirement:

- WL capacity is 30% of berths per class.
- Booking beyond the limit fails.
- Remaining WL passengers after chart preparation are automatically cancelled with full refund.

Validations:

- Booking exactly at the WL limit is allowed.
- Booking beyond the limit fails.
- WL position must be FIFO.
- Remaining WL passengers must not remain active after chart preparation.
- Automatic cancellation must be logged.

The rounding method for 30% capacity also requires explicit documentation.

## BR-09: Promotion Order

Requirement:

- Earliest eligible RAC passenger is promoted to CNF.
- Then WL passengers are promoted to RAC.
- Journey segments must fit.
- If one passenger does not fit, check the next passenger.

Validations:

- Sort by stable creation sequence.
- Never promote a passenger whose segment range conflicts.
- Do not stop merely because the first candidate does not fit.
- Log every successful promotion.
- Recalculate occupancy after every promotion.

## BR-10: Fare Calculation

Requirement:

```text
Fare = class rate per km × chargeable distance
```

Additional rules:

- AC minimum chargeable distance: 200 km.
- Reservation fee:
  - SL: Rs 20.
  - 3A: Rs 40.
  - 2A: Rs 60.
- GST: 5% on AC classes only.

Validations:

- Class rate must exist in JSON.
- Distance must not be negative.
- GST must not apply to SL.
- Reservation fee must match class.
- Fare must not be charged to children under 5.

## BR-11: Refund Calculation

Requirement:

- Confirmed cancellation:
  - 48 hours or more: 75% refund.
  - 12–48 hours: 50% refund.
  - 4–12 hours: 25% refund.
  - After chart: no refund.
- RAC/WL:
  - Rs 60 deduction.
  - Cancellation allowed until 30 minutes before departure.
- Minimum class deduction applies.

Validations:

- Boundary timestamps must be handled consistently.
- Cancellation after the permitted cutoff must fail or return zero according to the approved policy.
- Refund cannot exceed the amount paid.
- Refund cannot be negative.
- Confirmed Tatkal has no refund.

## BR-12: Partial Cancellation

Requirement:

- Recalculate concessions for remaining passengers.
- If the only senior passenger is removed, remaining passengers revert to GENERAL fare.

Validations:

- Selected passengers must belong to the booking.
- At least one passenger must remain for a partial cancellation.
- Removed passengers must not continue occupying berth segments.
- Remaining fares must be recalculated.
- The booking must not retain an invalid quota.

# 11. Required edge cases

The implementation and tests must explicitly cover:

1. Booking exactly at the WL limit.
2. Booking one passenger beyond the WL limit.
3. A cancelled berth usable only by a later WL passenger with a shorter journey.
4. RAC pair where one passenger cancels.
5. RAC promotion when the earliest passenger does not fit but a later passenger does.
6. Senior passenger using Tatkal:
   - Eligible for senior classification.
   - No concession under Tatkal.
7. Child under 5:
   - No berth.
   - No fare.
   - Must still be linked to the booking.
8. Child under 12 without an accompanying adult.
9. Booking from the last station.
10. Booking to the first station or from the first station.
11. Same berth used for `A→B` and `B→C`.
12. Overlapping `A→C` and `B→D`, which must not share a berth.
13. Same origin and destination.
14. Invalid station order.
15. Invalid station code.
16. Booking six passengers, the maximum allowed.
17. Booking seven passengers, which must fail.
18. Mixed-gender LADIES booking.
19. SENIOR booking without an eligible senior.
20. Partial cancellation removing the only senior passenger.
21. Partial cancellation removing one member of a family.
22. Cancellation exactly at 48 hours.
23. Cancellation exactly at 12 hours.
24. Cancellation exactly at 4 hours.
25. RAC/WL cancellation exactly 30 minutes before departure.
26. Cancellation after chart preparation.
27. Tatkal booking before opening.
28. Tatkal confirmed cancellation.
29. No vacant full berth during chart preparation.
30. Unused LADIES quota conversion.
31. Multiple quota conversions in one class.
32. RAC capacity rounding boundary.
33. WL capacity rounding boundary.
34. Duplicate booking identifiers.
35. Duplicate passenger identifiers.
36. Missing or malformed train configuration.
37. Invalid berth preference.
38. Invalid class code.
39. Missing fare rate.
40. Repeated cancellation of the same passenger.
41. Repeated chart preparation.
42. Promotion after a cancellation with multiple eligible candidates.
43. Deterministic ordering when several passengers are equally eligible.
44. Full booking with infants only.
45. Booking from the last station, where there are no onward segments.

The last-station case requires an explicit product decision because a passenger boarding at the final station has no onward travel segment. The system should either reject it as invalid or support it as a zero-segment reservation according to the expected test data.

# 12. Implemented policy decisions

The brief leaves some details unspecified; this implementation resolves them as follows and records them in `docs/decision_log.md`:

- Exact class rate card values.
- Minimum cancellation deduction for each class.
- Rounding method for 10% RAC capacity.
- Rounding method for 30% WL capacity.
- Fare rounding policy.
- Whether a multi-passenger booking is atomic.
- Whether all passengers in one booking must receive the same status.
- Handling of same-station journeys.
- Handling of booking from the last station.
- Exact Tatkal quota capacity.
- Whether quota limits are independent from physical berth limits.
- Whether chart preparation immediately freezes all further operations.
- Whether a RAC passenger receives a full berth only when the entire journey fits.
- Exact command syntax and expected output format.

These decisions are recorded in `docs/decision_log.md` and reflected in the implementation and regression tests.

# 13. Implemented System Mapping & Module Ownership

- **Configuration (`src/config/train_config.py`)**: Loads and validates JSON train definitions (`data/sample_train.json`) including stations, distances, classes, coaches, berth types, quota capacities, and rate cards.
- **Domain Models (`src/models/`)**: Dataclasses and enums for `Train`, `Route`, `Station`, `Coach`, `Berth`, `Passenger`, `Booking`, `PassengerReservation`, `RACAllocation`, `WaitlistEntry`, `FareBreakdown`, `CancellationRecord`, `Chart`, and `EventLogEntry`.
- **Algorithms (`src/algorithms/segment_availability.py`)**: 11-bit segment bitmask engine (`O(1)` mask creation, availability check, occupy, release).
- **Services (`src/services/`)**: `BookingService`, `CancellationService`, `PromotionService`, `ChartService`, `BerthAllocationService`, `RACService`, `WaitlistService`, `QuotaService`, `FareService`, `RefundService`, `SegmentService`, and `EventLogService`.
- **Commands (`src/commands/`)**: JSON Lines `CommandParser`, `CommandRunner`, and `src/main.py` CLI (`--train`, `--commands`, `--output`, `--log`, `--interactive`).
- **Decision Log**: See [decision_log.md](decision_log.md) for `DL-01` through `DL-14`.
- **Module Ownership**: See [design_document.md](design_document.md#5-module-ownership-team-template) and `readme.md` for team-member assignment placeholders.

