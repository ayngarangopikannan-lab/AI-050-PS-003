
from datetime import datetime
import math
from typing import Any, Dict, List, Optional, Tuple

from src.algorithms.segment_availability import create_journey_mask, release_berth
from src.models.booking import Booking
from src.models.coach import Coach
from src.models.passenger import Passenger
from src.models.passenger_reservation import PassengerReservation
from src.models.train import Train
from src.repositories.booking_repository import BookingRepository
from src.services.berth_allocation_service import BerthAllocationService
from src.services.cancellation_service import CancellationService
from src.services.chart_service import ChartService
from src.services.event_log_service import EventLogService
from src.services.fare_service import FareService
from src.services.promotion_service import PromotionService
from src.services.quota_service import QuotaService
from src.services.rac_service import RACService
from src.services.refund_service import RefundService
from src.services.waitlist_service import WaitlistService


def _round_capacity(value: float, mode: str = "ceil") -> int:
    if mode == "floor":
        return math.floor(value)
    if mode == "round":
        return round(value)
    return math.ceil(value)


class BookingService:

    def __init__(
        self,
        train: Optional[Train] = None,
        repository: Optional[BookingRepository] = None,
        auto_load: Optional[bool] = None,
        enforce_unique_passenger_ids: Optional[bool] = None,
    ) -> None:
        self.train = train
        self.quota_service = QuotaService(
            quota_config=train.quota_config if train else None
        )
        self.berth_service = BerthAllocationService()
        self.fare_service = FareService(
            fare_config=train.fare_config if train and train.fare_config else None,
            tatkal_premium_rate=float(
                train.policy_config.get("tatkal_premium_rate", 0.30)
            )
            if train and train.policy_config
            else 0.30,
        )
        policy = train.policy_config if train and train.policy_config else {}
        self.refund_service = RefundService(
            rac_wl_deduction=float(policy.get("rac_wl_cancellation_deduction", 60.0)),
            rac_wl_cutoff_minutes=int(
                policy.get("rac_wl_cancellation_cutoff_minutes", 30)
            ),
        )
        self.cancellation_service = CancellationService()
        self.chart_service = ChartService(
            chart_hours_before=int(policy.get("chart_hours_before", 4))
        )
        self.event_log = EventLogService()

        self.bookings: List[Booking] = []
        self.reservations: Dict[str, List[PassengerReservation]] = {}
        self.reservation_lookup: Dict[tuple, PassengerReservation] = {}
        self._booking_sequence: int = 0
        self._passenger_sequence: int = 0
        self.is_chart_finalized: bool = False
        self.final_chart = None

        # Track quota berth ownership per class -> quota -> set of berth_ids
        self.quota_berth_ids: Dict[str, Dict[str, set]] = {}

        # Per-class RAC, Waitlist, Promotion services when train is provided
        self.rac_services: Dict[str, RACService] = {}
        self.waitlist_services: Dict[str, WaitlistService] = {}
        self.promotion_services: Dict[str, PromotionService] = {}

        if train is not None:
            self._init_class_services(train)

        if auto_load is None:
            auto_load = train is None and repository is None

        if enforce_unique_passenger_ids is None:
            enforce_unique_passenger_ids = train is not None

        self.enforce_unique_passenger_ids = enforce_unique_passenger_ids
        self.enforce_unique_booking_ids = train is not None or auto_load is False
        self.repository = repository if repository is not None else (
            BookingRepository() if auto_load else None
        )

        if auto_load and self.repository is not None:
            self.load_bookings()

    def _init_class_services(self, train: Train) -> None:
        policy = train.policy_config or {}
        rac_pct = float(policy.get("rac_percentage", 0.10))
        wl_pct = float(policy.get("wl_percentage", 0.30))
        rounding_mode = str(policy.get("capacity_rounding", "ceil"))

        for class_type in train.classes:
            class_coaches = [c for c in train.coaches if c.class_type == class_type]
            total_berths = sum(len(c.berths) for c in class_coaches)
            rac_limit = _round_capacity(total_berths * rac_pct, rounding_mode)
            wl_limit = _round_capacity(total_berths * wl_pct, rounding_mode)

            rac_svc = RACService(rac_limit=rac_limit)
            wl_svc = WaitlistService(wl_limit=wl_limit)
            promo_svc = PromotionService(rac_svc, wl_svc)

            self.rac_services[class_type] = rac_svc
            self.waitlist_services[class_type] = wl_svc
            self.promotion_services[class_type] = promo_svc
            self.quota_berth_ids[class_type] = {
                q: set() for q in ("GENERAL", "LADIES", "SENIOR", "TATKAL")
            }

    def save_bookings(self) -> None:
        if self.repository is None:
            return

        data = []

        for booking in self.bookings:
            data.append({
                "booking_id": booking.booking_id,
                "source_station": booking.source_station,
                "destination_station": booking.destination_station,
                "quota": booking.quota,
                "class_type": booking.class_type,
                "fare_total": booking.fare_total,
                "refund_total": booking.refund_total,
                "status": booking.status,
                "passengers": [
                    {
                        "passenger_id": p.passenger_id,
                        "name": p.name,
                        "age": p.age,
                        "gender": p.gender,
                        "berth_preference": p.berth_preference,
                    }
                    for p in booking.passengers
                ],
                "reservations": [
                    {
                        "passenger_id": r.passenger.passenger_id,
                        "status": r.status,
                        "berth_id": r.berth_id,
                        "coach_id": r.coach_id,
                        "waiting_number": r.waiting_number,
                        "rac_number": r.rac_number,
                        "fare": r.fare,
                        "refund": r.refund,
                    }
                    for r in self.reservations.get(booking.booking_id, [])
                ],
            })

        self.repository.save_all(data)

    def load_bookings(self) -> None:
        if self.repository is None:
            return
        data = self.repository.load_all()

        for item in data:
            passengers = [
                Passenger(
                    passenger_id=p["passenger_id"],
                    name=p["name"],
                    age=p["age"],
                    gender=p["gender"],
                    berth_preference=p.get("berth_preference", "NO_PREFERENCE"),
                )
                for p in item["passengers"]
            ]

            booking = Booking(
                booking_id=item["booking_id"],
                passengers=passengers,
                source_station=item["source_station"],
                destination_station=item["destination_station"],
                quota=item["quota"],
                class_type=item.get("class_type", "SL"),
                fare_total=item.get("fare_total", 0.0),
                refund_total=item.get("refund_total", 0.0),
                status=item.get("status", "ACTIVE"),
            )

            self.bookings.append(booking)

            passenger_map = {p.passenger_id: p for p in passengers}
            reservations = []

            for r in item.get("reservations", []):
                passenger = passenger_map.get(r["passenger_id"])
                if passenger is None:
                    continue

                reservation = PassengerReservation(
                    passenger=passenger,
                    status=r["status"],
                    berth_id=r.get("berth_id"),
                    coach_id=r.get("coach_id"),
                    waiting_number=r.get("waiting_number"),
                    rac_number=r.get("rac_number"),
                    booking_id=booking.booking_id,
                    source_station=booking.source_station,
                    destination_station=booking.destination_station,
                    class_type=booking.class_type,
                    quota=booking.quota,
                    fare=r.get("fare", 0.0),
                    refund=r.get("refund", 0.0),
                )
                reservations.append(reservation)
                self.reservation_lookup[(booking.booking_id, passenger.passenger_id)] = reservation

            self.reservations[booking.booking_id] = reservations

        print(f"Loaded {len(self.bookings)} saved bookings.")

    def _validate_passengers(self, passengers: List[Passenger]) -> None:
        if not 1 <= len(passengers) <= 6:
            raise ValueError("Booking must contain 1 to 6 passengers")

        seen_in_booking = set()
        for p in passengers:
            if not p.name or not str(p.name).strip():
                raise ValueError("Passenger name cannot be blank")
            if p.age < 0:
                raise ValueError(f"Passenger age cannot be negative: {p.age}")
            g = (p.gender or "").strip().lower()
            if g not in ("male", "female", "m", "f"):
                raise ValueError(f"Invalid passenger gender: {p.gender}")
            BerthAllocationService.validate_berth_preference(p.berth_preference)
            if p.passenger_id in seen_in_booking:
                raise ValueError(f"Duplicate passenger ID in booking: {p.passenger_id}")
            seen_in_booking.add(p.passenger_id)

            if self.enforce_unique_passenger_ids:
                for (_, existing_pid) in self.reservation_lookup.keys():
                    if existing_pid == p.passenger_id:
                        raise ValueError(
                            f"Duplicate passenger ID across bookings: {p.passenger_id}"
                        )

        has_child_under_12 = any(p.is_child_under_12 for p in passengers)
        has_adult = any(p.is_adult for p in passengers)
        if has_child_under_12 and not has_adult:
            raise ValueError(
                "Child under 12 must be accompanied by an adult (age >= 18)"
            )

    def _get_class_coaches(
        self, coaches: List[Coach], class_type: str
    ) -> List[Coach]:
        matched = [c for c in coaches if c.class_type.upper() == class_type.upper()]
        return matched

    def _get_berths_eligible_for_quota(
        self,
        class_coaches: List[Coach],
        class_type: str,
        quota: str,
    ) -> List[Coach]:
        """Filter or order coaches' berths respecting un-converted quota pools before chart prep."""
        if not self.quota_service.has_configured_quotas(class_type) or self.is_chart_finalized:
            return class_coaches

        q_upper = quota.upper()
        quota_cap = self.quota_service.quota_capacities[class_type].get(q_upper, 0)
        owned_berths = self.quota_berth_ids[class_type][q_upper]

        # Berths owned by OTHER quotas are off-limits for new CNF allocations before chart prep
        other_owned = set()
        for other_q, berth_set in self.quota_berth_ids[class_type].items():
            if other_q != q_upper:
                other_owned |= berth_set

        # If this quota has reached its berth cap, it may only reuse its ALREADY owned berths
        # on non-overlapping segments, and cannot claim a new unowned berth.
        can_claim_new = len(owned_berths) < quota_cap

        filtered_coaches: List[Coach] = []
        for coach in class_coaches:
            eligible_berths = []
            for b in coach.berths:
                if b.berth_id in other_owned:
                    continue
                if not can_claim_new and b.berth_id not in owned_berths:
                    continue
                eligible_berths.append(b)
            if eligible_berths:
                filtered_coaches.append(
                    Coach(
                        coach_id=coach.coach_id,
                        class_type=coach.class_type,
                        berths=eligible_berths,
                        sequence_number=coach.sequence_number,
                    )
                )
        return filtered_coaches

    def _sync_quota_ownership_for_class(self, class_type: str) -> None:
        if class_type not in self.quota_berth_ids:
            return
        for q in self.quota_berth_ids[class_type]:
            self.quota_berth_ids[class_type][q].clear()
        for res in self.reservation_lookup.values():
            if (
                res.class_type == class_type
                and res.status == "CNF"
                and res.berth_id is not None
            ):
                q_key = res.pool_quota or res.quota
                self.quota_berth_ids[class_type][q_key].add(res.berth_id)

        if self.quota_service.has_configured_quotas(class_type):
            for q, bset in self.quota_berth_ids[class_type].items():
                self.quota_service.quota_used[class_type][q] = len(bset)

    def book_ticket(
        self,
        booking_id: str,
        passengers: List[Passenger],
        source: str,
        destination: str,
        quota: str,
        coaches: Optional[List[Coach]] = None,
        start_index: Optional[int] = None,
        end_index: Optional[int] = None,
        class_type: str = "SL",
        booking_time: Optional[datetime] = None,
    ) -> Tuple[Booking, List[PassengerReservation]]:
        if self.is_chart_finalized:
            raise ValueError("Booking rejected: chart has already been prepared")

        if not booking_id or not str(booking_id).strip():
            raise ValueError("Booking ID cannot be empty")
        if self.enforce_unique_booking_ids and booking_id in self.reservations:
            raise ValueError(f"Duplicate booking ID: {booking_id}")

        class_type = class_type.upper()
        quota = quota.upper()
        booking_ts = booking_time or datetime.now()

        if self.train is not None:
            if class_type not in self.train.classes:
                raise ValueError(f"Invalid class: {class_type}")
            start_index, end_index = self.train.route.get_segment_range(
                source, destination
            )
            distance = self.train.route.get_distance(source, destination)
            coaches = self.train.coaches
        else:
            if coaches is None:
                raise ValueError("coaches must be provided when train is not configured")
            if start_index is None or end_index is None:
                raise ValueError("start_index and end_index are required")
            distance = None

        self._validate_passengers(passengers)

        if not self.quota_service.validate_quota(passengers, quota):
            raise ValueError("Quota eligibility failed")

        if quota == "TATKAL" and self.train is not None:
            open_days = int(
                self.train.policy_config.get("tatkal_open_days_before", 1)
            )
            self.quota_service.validate_tatkal_timing(
                booking_ts, self.train.departure_datetime, open_days
            )

        self._booking_sequence += 1
        booking = Booking(
            booking_id=booking_id,
            passengers=passengers,
            source_station=source,
            destination_station=destination,
            quota=quota,
            booking_time=booking_ts,
            class_type=class_type,
            created_sequence=self._booking_sequence,
            original_quota=quota,
        )

        # Legacy simple mode (no train object configured, e.g., existing unit tests)
        if self.train is None:
            reservations: List[PassengerReservation] = []
            for passenger in passengers:
                berth = None
                if not passenger.is_infant:
                    berth = self.berth_service.allocate_berth(
                        coaches,
                        start_index,
                        end_index,
                        passenger.berth_preference,
                    )
                reservation = PassengerReservation(
                    passenger=passenger,
                    status="CNF" if (berth or passenger.is_infant) else "WL",
                    berth_id=berth.berth_id if berth else None,
                    coach_id=berth.coach_id if berth else None,
                    booking_id=booking_id,
                    source_station=source,
                    destination_station=destination,
                    start_index=start_index,
                    end_index=end_index,
                    class_type=class_type,
                    quota=quota,
                    is_infant=passenger.is_infant,
                )
                reservations.append(reservation)
                self.reservation_lookup[(booking_id, passenger.passenger_id)] = reservation

            self.bookings.append(booking)
            self.reservations[booking_id] = reservations
            self.save_bookings()
            return booking, reservations

        # Full train engine mode with CNF -> RAC -> WL + atomic rollback
        class_coaches = self._get_class_coaches(coaches, class_type)
        rac_service = self.rac_services[class_type]
        waitlist_service = self.waitlist_services[class_type]

        # Track tentative state so we can roll back atomically if WL limit is exceeded
        tentative_cnf_berths: List[Any] = []
        tentative_rac_allocs: List[Any] = []
        reservations_by_pid: Dict[int, PassengerReservation] = {}

        try:
            # 1. Allocate CNF berths honoring quota pool & family/lower-berth rules
            # Allocate berth-by-berth while respecting quota cap:
            # If quota cap allows K more berths (beyond already-owned), filter eligible berths dynamically.
            eligible_coaches = self._get_berths_eligible_for_quota(
                class_coaches, class_type, quota
            )
            quota_cap = (
                self.quota_service.quota_capacities[class_type].get(quota, 0)
                if self.quota_service.has_configured_quotas(class_type)
                else None
            )
            owned_berths = set(self.quota_berth_ids[class_type][quota])

            allocated_map = self.berth_service.allocate_group_berths(
                eligible_coaches, passengers, start_index, end_index
            )

            # Enforce quota cap if multiple new berths were claimed in one booking
            if quota_cap is not None and not self.is_chart_finalized:
                # Re-verify how many distinct berths would be owned after this booking
                new_berths = [
                    b
                    for b in allocated_map.values()
                    if b is not None and b.berth_id not in owned_berths
                ]
                distinct_new = {b.berth_id for b in new_berths}
                excess = len(owned_berths) + len(distinct_new) - quota_cap
                if excess > 0:
                    # Release excess CNF allocations (from last-allocated non-priority passengers)
                    # keeping as many as fit within quota_cap, while not leaving child < 12 alone
                    req_mask = create_journey_mask(start_index, end_index)
                    berth_passengers_rev = [
                        p for p in reversed(passengers) if not p.is_infant and allocated_map.get(p.passenger_id) is not None
                    ]
                    released_berth_ids = set()
                    for p in berth_passengers_rev:
                        b = allocated_map[p.passenger_id]
                        if b.berth_id in owned_berths:
                            continue
                        b.occupancy_mask = release_berth(b.occupancy_mask, req_mask)
                        allocated_map[p.passenger_id] = None
                        released_berth_ids.add(b.berth_id)
                        if len(owned_berths) + len(distinct_new - released_berth_ids) <= quota_cap:
                            break

            # Ensure BR-03: no child (5<=age<12) stays CNF in a coach without an accompanying adult in CNF
            children_5_to_11 = [
                p for p in passengers if not p.is_infant and p.is_child_under_12
            ]
            for child in children_5_to_11:
                c_berth = allocated_map.get(child.passenger_id)
                if c_berth is not None:
                    has_adult_in_coach = any(
                        p.is_adult
                        and allocated_map.get(p.passenger_id) is not None
                        and allocated_map[p.passenger_id].coach_id == c_berth.coach_id
                        for p in passengers
                    )
                    if not has_adult_in_coach:
                        req_mask = create_journey_mask(start_index, end_index)
                        c_berth.occupancy_mask = release_berth(c_berth.occupancy_mask, req_mask)
                        allocated_map[child.passenger_id] = None

            for p in passengers:
                berth = allocated_map.get(p.passenger_id)
                if berth is not None:
                    tentative_cnf_berths.append(berth)

            # 2. Allocate RAC or collect WL for unconfirmed non-infant passengers
            wl_candidates: List[PassengerReservation] = []

            for p in passengers:
                self._passenger_sequence += 1
                fare_bd = self.fare_service.calculate_fare_breakdown(
                    distance=distance,
                    class_type=class_type,
                    quota=quota,
                    passenger_age=p.age,
                    passenger_gender=p.gender,
                )

                if p.is_infant:
                    res = PassengerReservation(
                        passenger=p,
                        status="CNF",
                        berth_id=None,
                        coach_id=None,
                        booking_id=booking_id,
                        source_station=source,
                        destination_station=destination,
                        start_index=start_index,
                        end_index=end_index,
                        class_type=class_type,
                        quota=quota,
                        fare=0.0,
                        fare_breakdown=fare_bd,
                        created_sequence=self._passenger_sequence,
                        is_infant=True,
                        pool_quota=quota,
                    )
                    reservations_by_pid[p.passenger_id] = res
                    continue

                cnf_berth = allocated_map.get(p.passenger_id)
                if cnf_berth is not None:
                    res = PassengerReservation(
                        passenger=p,
                        status="CNF",
                        berth_id=cnf_berth.berth_id,
                        coach_id=cnf_berth.coach_id,
                        booking_id=booking_id,
                        source_station=source,
                        destination_station=destination,
                        start_index=start_index,
                        end_index=end_index,
                        class_type=class_type,
                        quota=quota,
                        fare=fare_bd.total_fare,
                        fare_breakdown=fare_bd,
                        created_sequence=self._passenger_sequence,
                        pool_quota=quota,
                    )
                    reservations_by_pid[p.passenger_id] = res
                    continue

                # Try RAC
                rac_alloc = rac_service.allocate_rac(
                    coaches=class_coaches,
                    passenger_id=p.passenger_id,
                    booking_id=booking_id,
                    source_station=source,
                    destination_station=destination,
                    start_index=start_index,
                    end_index=end_index,
                    class_type=class_type,
                )
                if rac_alloc is not None:
                    tentative_rac_allocs.append(rac_alloc)
                    res = PassengerReservation(
                        passenger=p,
                        status="RAC",
                        berth_id=rac_alloc.berth_id,
                        coach_id=rac_alloc.coach_id,
                        rac_number=rac_alloc.rac_number,
                        rac_slot=rac_alloc.slot_index,
                        booking_id=booking_id,
                        source_station=source,
                        destination_station=destination,
                        start_index=start_index,
                        end_index=end_index,
                        class_type=class_type,
                        quota=quota,
                        fare=fare_bd.total_fare,
                        fare_breakdown=fare_bd,
                        created_sequence=self._passenger_sequence,
                        pool_quota=quota,
                    )
                    reservations_by_pid[p.passenger_id] = res
                    continue

                # Needs Waitlist
                res = PassengerReservation(
                    passenger=p,
                    status="WL",
                    booking_id=booking_id,
                    source_station=source,
                    destination_station=destination,
                    start_index=start_index,
                    end_index=end_index,
                    class_type=class_type,
                    quota=quota,
                    fare=fare_bd.total_fare,
                    fare_breakdown=fare_bd,
                    created_sequence=self._passenger_sequence,
                    pool_quota=quota,
                )
                wl_candidates.append(res)
                reservations_by_pid[p.passenger_id] = res

            # 3. Check WL capacity atomically before adding to waitlist
            if wl_candidates and not waitlist_service.has_capacity(len(wl_candidates)):
                raise ValueError(
                    f"Waitlist limit ({waitlist_service.wl_limit}) exceeded for class {class_type}"
                )

            for wl_res in wl_candidates:
                waitlist_service.add_passenger(wl_res)

        except Exception:
            # Atomic rollback of tentative CNF berths and RAC allocations
            req_mask = create_journey_mask(start_index, end_index)
            for b in tentative_cnf_berths:
                b.occupancy_mask = release_berth(b.occupancy_mask, req_mask)
            for rac_alloc in tentative_rac_allocs:
                try:
                    rac_service.remove_passenger(
                        passenger_id=rac_alloc.passenger_id,
                        booking_id=booking_id,
                        coaches=class_coaches,
                    )
                except ValueError:
                    pass
            raise

        # Commit booking & reservations in original passenger order
        ordered_reservations = [reservations_by_pid[p.passenger_id] for p in passengers]
        booking.fare_total = round(sum(r.fare for r in ordered_reservations), 2)

        self.bookings.append(booking)
        self.reservations[booking_id] = ordered_reservations
        for res in ordered_reservations:
            self.reservation_lookup[(booking_id, res.passenger.passenger_id)] = res

        self._sync_quota_ownership_for_class(class_type)

        for res in ordered_reservations:
            self.event_log.log_event(
                event_type="BOOKING",
                timestamp=booking_ts,
                booking_id=booking_id,
                passenger_id=res.passenger.passenger_id,
                old_status=None,
                new_status=res.status,
                details=(
                    f"Class={class_type}, Quota={quota}, Route={source}->{destination}, "
                    f"Coach={res.coach_id}, Berth={res.berth_id}, "
                    f"RAC={res.rac_number}, WL={res.waiting_number}, Fare={res.fare}"
                ),
            )

        self.save_bookings()
        return booking, ordered_reservations

    def cancel_ticket(
        self,
        booking_id: str,
        passenger_ids: Optional[List[int]] = None,
        cancellation_time: Optional[datetime] = None,
    ) -> Dict[str, Any]:
        if booking_id not in self.reservations:
            raise ValueError(f"Booking not found: {booking_id}")

        booking = next((b for b in self.bookings if b.booking_id == booking_id), None)
        if booking is None:
            raise ValueError(f"Booking record missing: {booking_id}")

        reservations = self.reservations[booking_id]
        cancel_ts = cancellation_time or datetime.now()
        departure_dt = (
            self.train.departure_datetime if self.train is not None else cancel_ts
        )
        class_coaches = (
            self._get_class_coaches(self.train.coaches, booking.class_type)
            if self.train is not None
            else []
        )

        def berth_eligible_for_rac_promo(berth, allocation):
            if self.train is None or self.is_chart_finalized:
                return True
            self._sync_quota_ownership_for_class(booking.class_type)
            if not self.quota_service.has_configured_quotas(booking.class_type):
                return True
            res = self.reservation_lookup.get(
                (allocation.booking_id, allocation.passenger_id)
            )
            q = (res.pool_quota or res.quota) if res is not None else "GENERAL"
            owned = self.quota_berth_ids[booking.class_type][q]
            other_owned = set()
            for oq, oset in self.quota_berth_ids[booking.class_type].items():
                if oq != q:
                    other_owned |= oset
            if berth.berth_id in other_owned:
                return False
            cap = self.quota_service.quota_capacities[booking.class_type].get(q, 0)
            return berth.berth_id in owned or len(owned) < cap

        result = self.cancellation_service.cancel_booking(
            booking=booking,
            reservations=reservations,
            passenger_ids=passenger_ids,
            coaches=class_coaches,
            fare_service=self.fare_service,
            refund_service=self.refund_service,
            rac_service=self.rac_services.get(booking.class_type),
            waitlist_service=self.waitlist_services.get(booking.class_type),
            promotion_service=self.promotion_services.get(booking.class_type),
            reservation_lookup=self.reservation_lookup,
            route=self.train.route if self.train is not None else None,
            cancellation_time=cancel_ts,
            departure_datetime=departure_dt,
            is_chart_prepared=self.is_chart_finalized,
            event_log=self.event_log,
            berth_eligibility_fn=berth_eligible_for_rac_promo,
        )

        if self.train is not None:
            self._sync_quota_ownership_for_class(booking.class_type)

        self.save_bookings()
        return result

    def prepare_chart(self, current_time: Optional[datetime] = None):
        if self.train is None:
            raise ValueError("Train must be configured to finalize chart")
        if self.train.departure_datetime is None:
            raise ValueError("Train departure_datetime is required")

        chart = self.chart_service.finalize_train_chart(
            train=self.train,
            bookings=self.bookings,
            reservations_by_booking=self.reservations,
            reservation_lookup=self.reservation_lookup,
            quota_service=self.quota_service,
            rac_services=self.rac_services,
            waitlist_services=self.waitlist_services,
            promotion_services=self.promotion_services,
            refund_service=self.refund_service,
            event_log=self.event_log,
            current_time=current_time,
        )
        self.is_chart_finalized = True
        self.final_chart = chart
        for c_type in self.train.classes:
            self._sync_quota_ownership_for_class(c_type)
        return chart

