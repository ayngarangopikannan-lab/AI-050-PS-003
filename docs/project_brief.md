
# PS-003: Train Reservation with Quotas, RAC and Waitlist

**Domain:** Transport — Railway Ticketing  
**Difficulty:** High  
**Language:** Java 17+ or Python 3.10+  
**Team Rule:** One language per team, fixed in Week 1.

## 1. What You Are Building

Build the reservation engine for one train with multiple coaches and classes on a fixed route.

The system must:
- Allocate berths across partially overlapping journeys.
- Maintain quotas.
- Manage RAC and waitlist.
- Promote passengers on cancellation.
- Calculate fares and refunds.
- Prepare the final reservation chart.

The application must be command-file driven. No UI is required.

## 2. Core Functional Requirements

1. Train definition:
   - 12-station route with distances.
   - Classes: SL, 3A and 2A.
   - Coach and berth layouts:
     Lower, Middle, Upper, Side-Lower and Side-Upper.

2. Quotas per class:
   - GENERAL
   - LADIES
   - SENIOR
   - TATKAL

3. Book 1–6 passengers between any two stations with:
   - Berth preference.
   - Quota selection.

4. Allocate booking status:
   - CONFIRMED (CNF)
   - RAC
   - WAITLIST (WL)
   - Maintain running status per passenger.

5. Cancellation:
   - Full ticket cancellation.
   - Partial ticket cancellation.
   - Promote RAC → CNF.
   - Promote WL → RAC in order.

6. Fare calculation:
   - Class-based fare.
   - Distance slab.
   - Quota.
   - Concession.
   - Refund calculation.

7. Chart preparation:
   - Prepare 4 hours before departure.
   - Finalise berths.
   - Convert unfilled quotas.
   - Print coach chart and final waitlist.

## 3. Business Rules

### BR-01: Segment Availability
A berth is available A→B only if free for every inter-station segment between A and B.

The same berth may be sold to different passengers on non-overlapping segments.

### BR-02: Berth Preference
Lower berth priority:
- Passengers aged 60+.
- Women aged 45+.

Prioritise these passengers first, then others in booking order. Otherwise, allocate on a best-effort basis.

### BR-03: Family Allocation
- Keep family members in the same coach wherever possible.
- Never split a child under 12 from the accompanying adult.

### BR-04: LADIES Quota
- Accept all-female tickets only.
- Unused LADIES quota converts to GENERAL at chart preparation.

### BR-05: SENIOR Quota
Eligibility:
- Men aged 60+.
- Women aged 58+.

Concessions on base fare:
- Men: 40%.
- Women: 50%.

At least one eligible senior passenger must be present.

### BR-06: TATKAL
- Opens 1 day before departure.
- 30% premium.
- No concessions.
- No refund on confirmed-ticket cancellation.

### BR-07: RAC
- Two RAC passengers share one side-lower berth.
- RAC limit: 10% of berths per class.
- RAC passengers receive full berths at chart preparation if vacancies exist.

### BR-08: Waitlist
- Waitlist limit: 30% of berths per class.
- Booking fails beyond the limit.
- Any WL passenger remaining after chart preparation is automatically cancelled with a full refund.

### BR-09: Promotion Order
- Earliest eligible RAC passenger gets CNF.
- Then WL passengers are promoted to RAC.
- The passenger's journey segments must fit the available berth.
- If the earliest passenger does not fit, check the next eligible passenger.

### BR-10: Fare Calculation
Fare = Class rate per km × Chargeable distance.

Additional rules:
- Minimum chargeable distance for AC: 200 km.
- Reservation fee:
  - SL: Rs 20.
  - 3A: Rs 40.
  - 2A: Rs 60.
- GST: 5% on AC classes only.

### BR-11: Refund Calculation

Confirmed ticket cancellation:
- 48 hours or more: 75% refund.
- 12–48 hours: 50% refund.
- 4–12 hours: 25% refund.
- After chart preparation: No refund.
- Apply minimum deduction per class.

RAC/WL cancellation:
- Flat Rs 60 deduction.
- Applicable up to 30 minutes before departure.

### BR-12: Partial Cancellation
Recalculate concessions for remaining passengers.

If a SENIOR ticket loses its eligible senior passenger, it reverts to GENERAL fare.

## 4. Edge Cases

The system must explicitly handle:

1. Booking exactly at the WL limit.
2. Cancellation freeing a berth usable only by a later-WL passenger with a shorter journey.
3. RAC pair where one passenger cancels.
4. Senior passenger on TATKAL ticket.
5. Child under 5:
   - No berth.
   - No fare.
6. Booking from the last station.
7. A→B and B→C on one berth:
   - Legal when the journeys do not overlap in the inter-station segments.

## 5. Final Evaluation Expectations

Given the train definition and command file:

- Each passenger's status after every command must match expected output.
- Every promotion sequence must be reproducible and logged.
- The final chart must match the expected output exactly.
- Students must explain the segment-availability data structure chosen and its complexity.

## 6. Sample Data

Train definition JSON includes:
- Route.
- Coaches.
- Berth layouts.
- Quotas.
- Rate card.

The organisers will provide:
- 120 booking commands.
- 25 cancellations across 6 days.
- Expected status for 40 bookings.
- Expected chart.

Sample data files and visible expected outputs will be shared during Week 2.

The remaining hidden test set is used for evaluation.

## 7. Stretch Goals (Optional)

Extra credit in viva:

1. Multiple trains with a shared passenger ledger.
2. Dynamic fare rising at 60%, 80% and 90% occupancy.

## 8. Module Ownership

Split the project into named modules.

Record in the Week 1 design document:
- Module name.
- Responsible team member.
- Responsibilities.

Every member must commit to the repository and explain their own modules during the individual viva.

## 9. Timeline and Checkpoints

Release date, weekly checkpoint dates, final submission deadline and viva schedule will be shared through the next email.

## 10. How to Submit

Create a Git repository named:

**AI-050-PS-003**

Share the repository link by replying to the official email thread by the Week 2 checkpoint.

Final Week 4 submission must contain:

1. README.
2. Design document (PDF).
3. Test suite.
4. Decision log.
5. 5-minute demo video link.

Reply to the official email thread with the subject:

**AI-050 – Final Submission**

For queries, reply to the same email thread. Do not start a separate email.

## 11. Important Reminders

- Team changes are not permitted.
- Minimum passing score: 50/100.
- Code similarity above 40% with another team results in failure.
- Inability to modify your own code live during viva results in failure.

### Evaluation Breakdown

| Evaluation Criteria | Marks |
|---|---:|
| Business-rule correctness | 40 |
| Domain design | 20 |
| Validation | 15 |
| Tests | 10 |
| Code quality | 5 |
| Viva | 10 |
| **Total** | **100** |

## 12. Certificate

On successful completion, every member receives a Capstone Project Completion Certificate from 10 SECONDS.

Submit a copy to the Placement Department for your records.
