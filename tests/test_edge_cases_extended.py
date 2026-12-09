import copy
from datetime import timedelta
import json
from pathlib import Path
import unittest

from src.algorithms.segment_availability import create_journey_mask
from src.config.train_config import load_train_from_dict
from src.models.passenger import Passenger
from src.services.booking_service import BookingService


class TestEdgeCasesExtended(unittest.TestCase):
    """Comprehensive edge-case tests for BR-01 through BR-12 and infant policy."""

    def setUp(self):
        self.base_data = json.loads(
            Path("data/sample_train.json").read_text(encoding="utf-8")
        )
        self.train = load_train_from_dict(copy.deepcopy(self.base_data))
        self.service = BookingService(train=self.train, auto_load=False)
        self.dep = self.train.departure_datetime  # 2026-12-15T10:00:00

    def _make_pax(self, start_id, count, age=30, gender="Male", pref="NO_PREFERENCE"):
        return [
            Passenger(start_id + i, f"P{start_id + i}", age, gender, pref)
            for i in range(count)
        ]

    # ------------------------------------------------------------------
    # A. Child and family rules — BR-03
    # ------------------------------------------------------------------
    def test_child_below_12_requires_adult_18_plus_and_boundary_ages(self):
        # Age 11 with 17-year-old companion (no adult >= 18) must be rejected
        with self.assertRaises(ValueError):
            self.service.book_ticket(
                "C_TEEN",
                [Passenger(1, "Teen", 17, "Male"), Passenger(2, "Child11", 11, "Female")],
                "Station A",
                "Station D",
                "GENERAL",
                class_type="SL",
            )

        # Infant age 3 alone must be rejected
        with self.assertRaises(ValueError):
            self.service.book_ticket(
                "INF_ALONE",
                [Passenger(3, "Baby", 3, "Female")],
                "Station A",
                "Station D",
                "GENERAL",
                class_type="SL",
            )

        # Age 11 with adult age 18 succeeds and gets own berth; age 4 gets no berth & 0 fare; age 5 gets berth & fare
        _, res = self.service.book_ticket(
            "C_OK",
            [
                Passenger(4, "Adult18", 18, "Female"),
                Passenger(5, "Child11", 11, "Male"),
                Passenger(6, "Child5", 5, "Female"),
                Passenger(7, "Infant4", 4, "Male"),
            ],
            "Station A",
            "Station D",
            "GENERAL",
            class_type="SL",
        )
        self.assertEqual(res[0].status, "CNF")
        self.assertIsNotNone(res[0].berth_id)
        self.assertEqual(res[1].status, "CNF")
        self.assertEqual(res[1].coach_id, res[0].coach_id)
        self.assertIsNotNone(res[1].berth_id)
        self.assertEqual(res[2].status, "CNF")
        self.assertIsNotNone(res[2].berth_id)
        self.assertGreater(res[2].fare, 0.0)
        # Infant under 5: CNF ticket confirmation without berth or fare
        self.assertEqual(res[3].status, "CNF")
        self.assertTrue(res[3].is_infant)
        self.assertIsNone(res[3].berth_id)
        self.assertIsNone(res[3].coach_id)
        self.assertEqual(res[3].fare, 0.0)

    def test_infant_does_not_consume_berth_or_quota_capacity(self):
        # SL GENERAL has 12 berths. Book 11 berths first, leaving exact 1 berth in GENERAL.
        self.service.book_ticket("F1", self._make_pax(1, 6), "Station A", "Station L", "GENERAL", class_type="SL")
        self.service.book_ticket("F2", self._make_pax(7, 5), "Station A", "Station L", "GENERAL", class_type="SL")

        # Book 1 adult + 2 infants -> adult takes 12th CNF berth, both infants get CNF with no berth/no fare (no RAC!)
        _, res = self.service.book_ticket(
            "F_INF",
            [
                Passenger(12, "Mother", 30, "Female"),
                Passenger(13, "InfantA", 2, "Male"),
                Passenger(14, "InfantB", 4, "Female"),
            ],
            "Station A",
            "Station L",
            "GENERAL",
            class_type="SL",
        )
        self.assertEqual([r.status for r in res], ["CNF", "CNF", "CNF"])
        self.assertIsNotNone(res[0].berth_id)
        self.assertIsNone(res[1].berth_id)
        self.assertIsNone(res[2].berth_id)
        self.assertEqual(res[1].fare, 0.0)
        self.assertEqual(res[2].fare, 0.0)
        self.assertEqual(len(self.service.rac_services["SL"].get_rac_list()), 0)

    def test_child_never_separated_across_coaches_and_family_cohesion(self):
        # Make S1 have 1 free berth and S2 have 2 free berths (GENERAL=12, S1 has 10 berths, S2 has 10 berths)
        # Fill 9 in S1 (6 + 3) -> S1 has 1 free; fill 8 in S2? Wait: GENERAL cap is 12, so let's configure GENERAL=20
        data = copy.deepcopy(self.base_data)
        data["quotas"]["SL"] = {"GENERAL": 20, "LADIES": 0, "SENIOR": 0, "TATKAL": 0}
        train = load_train_from_dict(data)
        svc = BookingService(train=train, auto_load=False)

        # Fill 9 berths in S1 (1 free in S1), and 8 berths in S2 (2 free in S2):
        # Book 6 in S1, then 6 in S2 (goes to S2 since S1 only has 4 free), then 3 in S1 (S1 has 1 free), then 2 in S2 (S2 has 2 free)
        svc.book_ticket("B1", self._make_pax(1, 6), "Station A", "Station L", "GENERAL", class_type="SL")
        svc.book_ticket("B2", self._make_pax(7, 6), "Station A", "Station L", "GENERAL", class_type="SL")
        svc.book_ticket("B3", self._make_pax(13, 3), "Station A", "Station L", "GENERAL", class_type="SL")
        svc.book_ticket("B4", self._make_pax(16, 2), "Station A", "Station L", "GENERAL", class_type="SL")

        # Now S1 has 1 free berth and S2 has 2 free berths.
        # Book family of 2 adults + 1 child (age 9): child MUST share S2 with an adult (never alone in S1).
        _, fam_res = svc.book_ticket(
            "FAM_SPLIT",
            [
                Passenger(18, "Adult1", 35, "Male"),
                Passenger(19, "Adult2", 33, "Female"),
                Passenger(20, "Child9", 9, "Male"),
            ],
            "Station A",
            "Station L",
            "GENERAL",
            class_type="SL",
        )
        self.assertEqual([r.status for r in fam_res], ["CNF", "CNF", "CNF"])
        child_coach = fam_res[2].coach_id
        adult_coaches = {fam_res[0].coach_id, fam_res[1].coach_id}
        self.assertIn(child_coach, adult_coaches)

    def test_child_not_confirmed_alone_when_only_1_berth_per_coach_remains(self):
        data = copy.deepcopy(self.base_data)
        data["quotas"]["SL"] = {"GENERAL": 20, "LADIES": 0, "SENIOR": 0, "TATKAL": 0}
        train = load_train_from_dict(data)
        svc = BookingService(train=train, auto_load=False)

        # Leave 1 free in S1 and 1 free in S2
        svc.book_ticket("B1", self._make_pax(1, 6), "Station A", "Station L", "GENERAL", class_type="SL")
        svc.book_ticket("B2", self._make_pax(7, 6), "Station A", "Station L", "GENERAL", class_type="SL")
        svc.book_ticket("B3", self._make_pax(13, 3), "Station A", "Station L", "GENERAL", class_type="SL")
        svc.book_ticket("B4", self._make_pax(16, 3), "Station A", "Station L", "GENERAL", class_type="SL")

        # Book 1 adult + 1 child (age 8): only 1 berth free in S1 and 1 in S2 -> child cannot be put alone in S2 CNF
        _, res = svc.book_ticket(
            "NO_SPLIT",
            [Passenger(19, "Parent", 34, "Male"), Passenger(20, "Kid", 8, "Female")],
            "Station A",
            "Station L",
            "GENERAL",
            class_type="SL",
        )
        # If child was confirmed, child's coach MUST equal parent's coach; otherwise child drops to RAC/WL
        if res[1].status == "CNF":
            self.assertEqual(res[1].coach_id, res[0].coach_id)
        else:
            self.assertIn(res[1].status, ("RAC", "WL"))

    def test_family_prefers_coach_fitting_all_members_together(self):
        # S1 has 10 berths; occupy 7 in S1 (3 left in S1), S2 has 10 free.
        # Booking 4 family members must place all 4 together in S2 rather than 3 in S1 + 1 in S2.
        self.service.book_ticket("P1", self._make_pax(1, 6), "Station A", "Station L", "GENERAL", class_type="SL")
        self.service.book_ticket("P2", self._make_pax(7, 1), "Station A", "Station L", "GENERAL", class_type="SL")
        _, fam4 = self.service.book_ticket(
            "FAM4",
            self._make_pax(8, 4),
            "Station A",
            "Station L",
            "GENERAL",
            class_type="SL",
        )
        self.assertEqual({r.coach_id for r in fam4}, {"S2"})

    # ------------------------------------------------------------------
    # B. Lower berth priority — BR-02
    # ------------------------------------------------------------------
    def test_lower_berth_priority_boundaries_and_fallback(self):
        # S1 has 2 LOWER berths (berths 1 and 4). Occupy berth 1 first.
        self.service.book_ticket(
            "OCC_L1",
            [Passenger(1, "First", 30, "Male", "LOWER")],
            "Station A",
            "Station D",
            "GENERAL",
            class_type="SL",
        )
        # Only 1 LOWER berth left in S1 (berth 4).
        # Book YoungMan(25, pref=LOWER) BEFORE SeniorMale(60, pref=NO_PREFERENCE):
        # SeniorMale(60) MUST get the sole LOWER berth; YoungMan(25) must NOT beat him.
        _, res = self.service.book_ticket(
            "PRIO_TEST",
            [
                Passenger(2, "YoungMan", 25, "Male", "LOWER"),
                Passenger(3, "Senior60", 60, "Male", "NO_PREFERENCE"),
            ],
            "Station A",
            "Station D",
            "GENERAL",
            class_type="SL",
        )
        berth_types = {b.berth_id: b.berth_type for b in self.train.coaches[0].berths}
        self.assertEqual(berth_types[res[1].berth_id], "LOWER")
        self.assertNotEqual(berth_types[res[0].berth_id], "LOWER")

        # Now test female 45+ priority (45F gets LOWER in S2 if S1 has no LOWER left) and fallback when NO LOWER exists:
        # Occupy both LOWER berths in S2 (11 and 14) on Station A->D
        data = copy.deepcopy(self.base_data)
        data["coaches"] = [data["coaches"][0]]  # single coach S1 with 2 LOWER berths (1, 4)
        data["classes"] = ["SL"]
        data["fare_rates"] = {"SL": data["fare_rates"]["SL"]}
        data["quotas"] = {"SL": {"GENERAL": 10, "LADIES": 0, "SENIOR": 0, "TATKAL": 0}}
        train = load_train_from_dict(data)
        svc = BookingService(train=train, auto_load=False)

        # Eligible female 45 gets first LOWER berth, ineligible female 44 does not override eligible 60M
        _, r_f45 = svc.book_ticket(
            "F45_M60",
            [
                Passenger(10, "F44", 44, "Female", "LOWER"),
                Passenger(11, "F45", 45, "Female", "NO_PREFERENCE"),
                Passenger(12, "M60", 60, "Male", "NO_PREFERENCE"),
            ],
            "Station A",
            "Station D",
            "GENERAL",
            class_type="SL",
        )
        s1_types = {b.berth_id: b.berth_type for b in train.coaches[0].berths}
        self.assertEqual(s1_types[r_f45[1].berth_id], "LOWER")
        self.assertEqual(s1_types[r_f45[2].berth_id], "LOWER")
        self.assertNotEqual(s1_types[r_f45[0].berth_id], "LOWER")

        # All LOWER berths are now occupied; another senior (65M) still gets best-effort CNF on non-LOWER berth
        _, r_fallback = svc.book_ticket(
            "FALLBACK_SR",
            [Passenger(13, "M65", 65, "Male", "LOWER")],
            "Station A",
            "Station D",
            "GENERAL",
            class_type="SL",
        )
        self.assertEqual(r_fallback[0].status, "CNF")
        self.assertNotEqual(s1_types[r_fallback[0].berth_id], "LOWER")

    # ------------------------------------------------------------------
    # C. Tatkal rules — BR-06
    # ------------------------------------------------------------------
    def test_tatkal_opening_timestamp_boundary_and_female_senior_ac(self):
        exact_open = self.dep - timedelta(days=1)

        # 1 second before opening must be rejected
        with self.assertRaises(ValueError):
            self.service.book_ticket(
                "T_1S_EARLY",
                [Passenger(1, "Early", 30, "Male")],
                "Station A",
                "Station D",
                "TATKAL",
                class_type="3A",
                booking_time=exact_open - timedelta(seconds=1),
            )

        # At exact opening time must be accepted
        _, res = self.service.book_ticket(
            "T_EXACT_OPEN",
            [Passenger(2, "SrLady", 60, "Female")],
            "Station A",
            "Station D",
            "TATKAL",
            class_type="3A",
            booking_time=exact_open,
        )
        self.assertEqual(res[0].status, "CNF")
        # 3A 250km: base=250*1.5=375, tatkal=112.5, res=40, concession=0 -> taxable=527.5, GST 5%=26.375 -> 553.88
        self.assertEqual(res[0].fare_breakdown.concession, 0.0)
        self.assertEqual(res[0].fare_breakdown.tatkal_premium, 112.5)
        self.assertEqual(res[0].fare, 553.88)

        # Confirmed Tatkal cancellation gives 0 refund
        out = self.service.cancel_ticket(
            "T_EXACT_OPEN", cancellation_time=self.dep - timedelta(hours=12)
        )
        self.assertEqual(out["total_refund"], 0.0)

    # ------------------------------------------------------------------
    # D. RAC and waitlist — BR-07, BR-08, BR-09
    # ------------------------------------------------------------------
    def test_third_rac_passenger_cannot_join_full_rac_pair_and_wl_skips_incompatible_segments(self):
        # 20-berth SL: GENERAL=12, RAC limit = 2 (1 SL berth), WL limit = 6.
        self.service.book_ticket("G1", self._make_pax(1, 6), "Station A", "Station L", "GENERAL", class_type="SL")
        self.service.book_ticket("G2", self._make_pax(7, 6), "Station A", "Station L", "GENERAL", class_type="SL")

        # 2 RAC share 1 SL berth; 3rd goes to WL (not slot 2 on same SL berth!)
        _, mixed = self.service.book_ticket("M3", self._make_pax(13, 3), "Station A", "Station L", "GENERAL", class_type="SL")
        self.assertEqual([r.status for r in mixed], ["RAC", "RAC", "WL"])
        self.assertEqual(mixed[0].berth_id, mixed[1].berth_id)
        self.assertIsNone(mixed[2].berth_id)

        # Test 2-berth RAC (4 RAC slots on 40 berths) where a 3rd RAC passenger goes to a DIFFERENT SL berth:
        data = copy.deepcopy(self.base_data)
        # Double SL coaches to 40 berths (RAC limit = 4)
        s3 = copy.deepcopy(data["coaches"][0])
        s3["coach_id"] = "S3"
        for i, b in enumerate(s3["berths"], start=51):
            b["berth_id"] = i
        s4 = copy.deepcopy(data["coaches"][1])
        s4["coach_id"] = "S4"
        for i, b in enumerate(s4["berths"], start=61):
            b["berth_id"] = i
        data["coaches"] = [data["coaches"][0], data["coaches"][1], s3, s4]
        data["classes"] = ["SL"]
        data["fare_rates"] = {"SL": data["fare_rates"]["SL"]}
        data["quotas"] = {"SL": {"GENERAL": 32, "LADIES": 2, "SENIOR": 2, "TATKAL": 4}}
        train40 = load_train_from_dict(data)
        svc40 = BookingService(train=train40, auto_load=False)

        # Fill 32 GENERAL berths
        for idx in range(5):
            svc40.book_ticket(f"FG{idx}", self._make_pax(1 + idx * 6, 6), "Station A", "Station L", "GENERAL", class_type="SL")
        svc40.book_ticket("FG_LAST", self._make_pax(31, 2), "Station A", "Station L", "GENERAL", class_type="SL")

        # Book 3 RAC passengers -> first 2 share SL berth A, 3rd gets a DIFFERENT SL berth B
        _, r3 = svc40.book_ticket("RAC3", self._make_pax(33, 3), "Station A", "Station L", "GENERAL", class_type="SL")
        self.assertEqual([r.status for r in r3], ["RAC", "RAC", "RAC"])
        self.assertEqual(r3[0].berth_id, r3[1].berth_id)
        self.assertNotEqual(r3[2].berth_id, r3[0].berth_id)

    def test_wl_to_rac_promotion_skips_incompatible_segments(self):
        # Configure 20-berth SL with 12 GENERAL (only 1 SL berth left free for RAC, RAC limit = 2).
        # Occupy A->D and G->L on the RAC SL berth's slots? Better:
        # Put RAC1 (A->D) and RAC2 (G->L) on slot 0 of SL berth, and RAC3 (A->L) on slot 1 -> wait: rac_limit=2!
        # With rac_limit=2:
        # Occupy ALL 3 other SL berths with GENERAL? No, simpler:
        # 20-berth SL: fill GENERAL(12) for A->L, then book:
        # RAC1: A->D (slot 0 on SL berth), RAC2: A->L (slot 1 on SL berth) -> RAC full (2/2).
        # Actually if we put RAC1(A->D) + RAC_G_L(G->L) wait: rac_limit is 2 passengers total, so
        # Suppose RAC1 = A->L (slot 0), RAC2 = D->G (slot 1) -> RAC full (2/2).
        # Wait: if RAC1 = A->D (slot 0), RAC2 = A->L (slot 1), then WL1 = A->L, WL2 = G->L:
        # Wait: when RAC1(A->D) cancels? No, slot 0 becomes free for A->L too!
        # How do we make slot 0 have A->D and G->L occupied so ONLY D->G is free on slot 0?
        # Put a CNF passenger on that SL berth for A->D and G->L!
        # Look: if 12 GENERAL berths include the 4th SL berth occupied for A->D and G->L (Wait: GENERAL can occupy an SL berth for A->D + G->L!).
        # Wait: even simpler using 10-berth S1 (only 2 SL berths: 7 and 9; rac_limit = 1? No, 20-berth SL has rac_limit=2).
        # On 10-berth S1 with rac_limit = 2 (policy override or 20-berth):
        # Put 1 SL berth (7) CNF-occupied A->D + G->L, and ALL other SL berths (9, 17, 19) CNF-occupied A->L!
        data = copy.deepcopy(self.base_data)
        data["classes"] = ["SL"]
        data["fare_rates"] = {"SL": data["fare_rates"]["SL"]}
        data["quotas"] = {"SL": {"GENERAL": 16, "LADIES": 4, "SENIOR": 0, "TATKAL": 0}}
        # Keep only 1 SL berth in S1+S2 free on D->G by making S1+S2 have 17 non-SL? No, we have 4 SL berths total:
        # Occupy 12 non-SL berths (6 in S1, 6 in S2) + 3 SU/SL berths full A->L -> 15 GENERAL berths full A->L.
        # On 16th GENERAL berth (the 4th SL berth): occupy A->D and G->L!
        # Wait: GENERAL has 16 berths: if we book 15 pax A->L (takes 12 non-SL + 3 SU ->Wait: SU is 4 berths!).
        # In S1+S2 there are 12 regular + 4 SU + 4 SL = 20 berths!
        # Book 16 pax A->L -> takes 12 regular + 4 SU! Leaves all 4 SL berths free!
        # Now set GENERAL=16, LADIES=0, SENIOR=0, TATKAL=4? No, if GENERAL=16, RAC can use any of the 4 SL berths.
        # Instead, use 1 coach S1 with ONLY 1 SIDE_LOWER berth (berth 7), and set rac_limit=2 via 20% or 2-berth S1?
        # Wait: in a single coach with 10 berths and rac_percentage=0.20 (rac_limit=2):
        # Book 8 GENERAL A->L (takes 6 regular + 2 SU).
        # Book 1 TATKAL (berth 9 SL) A->L.
        # Book 1 LADIES (berth 7 SL) A->D and 1 LADIES (berth 7 SL) G->L! (Both share berth 7? Wait: LADIES cap=1 -> reuses berth 7!)
        # Wait: berth 7 has A->D and G->L! Only D->G is free on berth 7!
        # Actually, if we put 1 RAC (on berth 7 for D->G? No, berth 7 already has A->D and G->L CNF-occupied, so D->G is free for RAC!).
        # Suppose RAC1 is D->G (berth 7, slot 0), RAC2 is D->G (berth 7, slot 1) -> RAC full (2/2)!
        # Now WL1 wants A->L (conflicts with A->D and G->L on berth 7!), WL2 wants D->G (fits berth 7!).
        # When RAC1 cancels, WL1 (A->L) CANNOT fit berth 7, so WL1 is SKIPPED and WL2 (D->G) promotes to RAC!
        data = copy.deepcopy(self.base_data)
        data["coaches"] = [data["coaches"][0]]  # 10 berths: 6 reg + 2 SU + 2 SL (7 and 9)
        data["classes"] = ["SL"]
        data["fare_rates"] = {"SL": data["fare_rates"]["SL"]}
        data["quotas"] = {"SL": {"GENERAL": 8, "LADIES": 1, "SENIOR": 0, "TATKAL": 1}}
        data["policy"]["rac_percentage"] = 0.20  # rac_limit = 2
        data["policy"]["wl_percentage"] = 0.30   # wl_limit = 3
        train = load_train_from_dict(data)
        svc = BookingService(train=train, auto_load=False)

        # Fill 8 GENERAL (6 reg + 2 SU) for A->L
        svc.book_ticket("G1", self._make_pax(1, 6), "Station A", "Station L", "GENERAL", class_type="SL")
        svc.book_ticket("G2", self._make_pax(7, 2), "Station A", "Station L", "GENERAL", class_type="SL")
        # Fill 1 TATKAL (takes first SL berth: 7) for A->L
        svc.book_ticket("T1", self._make_pax(9, 1), "Station A", "Station L", "TATKAL", class_type="SL", booking_time=self.dep - timedelta(hours=12))
        # Fill 1 LADIES (takes second SL berth: 9) for A->D and G->L (reusing berth 9!)
        svc.book_ticket("L1", [Passenger(10, "Lady1", 25, "Female")], "Station A", "Station D", "LADIES", class_type="SL")
        svc.book_ticket("L2", [Passenger(11, "Lady2", 26, "Female")], "Station G", "Station L", "LADIES", class_type="SL")

        # Now only D->G is free on SL berth 9!
        # Book 2 RAC passengers on D->G (both fit berth 9!)
        _, r_rac1 = svc.book_ticket("R1", self._make_pax(12, 1), "Station D", "Station G", "GENERAL", class_type="SL")
        _, r_rac2 = svc.book_ticket("R2", self._make_pax(13, 1), "Station D", "Station G", "GENERAL", class_type="SL")
        self.assertEqual(r_rac1[0].status, "RAC")
        self.assertEqual(r_rac2[0].status, "RAC")

        # Book WL1 (A->L, incompatible with berth 9) and WL2 (D->G, compatible with berth 9!)
        _, r_wl1 = svc.book_ticket("W1", self._make_pax(14, 1), "Station A", "Station L", "GENERAL", class_type="SL")
        _, r_wl2 = svc.book_ticket("W2", self._make_pax(15, 1), "Station D", "Station G", "GENERAL", class_type="SL")
        self.assertEqual(r_wl1[0].status, "WL")
        self.assertEqual(r_wl2[0].status, "WL")

        # Cancel R1 -> slot frees on berth 9 (only D->G free). WL1 (A->L) must be skipped; WL2 (D->G) promotes to RAC!
        svc.cancel_ticket("R1", cancellation_time=self.dep - timedelta(days=2))
        self.assertEqual(r_wl1[0].status, "WL")
        self.assertEqual(r_wl1[0].waiting_number, 1)
        self.assertEqual(r_wl2[0].status, "RAC")
        self.assertEqual(r_wl2[0].berth_id, 9)

    def test_atomic_rollback_when_multi_passenger_booking_exceeds_wl_limit(self):
        # SL: GENERAL=12, RAC=2, WL=6. Fill 12 GENERAL + 2 RAC + 4 WL (total 18).
        self.service.book_ticket("G1", self._make_pax(1, 6), "Station A", "Station L", "GENERAL", class_type="SL")
        self.service.book_ticket("G2", self._make_pax(7, 6), "Station A", "Station L", "GENERAL", class_type="SL")
        self.service.book_ticket("RW1", self._make_pax(13, 6), "Station A", "Station L", "GENERAL", class_type="SL")
        # Now 2 WL slots remain. Booking 3 passengers must fail atomically without adding 2 WL!
        with self.assertRaises(ValueError):
            self.service.book_ticket("OVER", self._make_pax(19, 3), "Station A", "Station L", "GENERAL", class_type="SL")

        self.assertEqual(len(self.service.waitlist_services["SL"].get_waitlist()), 4)
        self.assertNotIn("OVER", self.service.reservations)

    # ------------------------------------------------------------------
    # E. Cancellation rules — BR-11 and BR-12
    # ------------------------------------------------------------------
    def test_refund_interior_slabs_wl_30min_cutoff_and_non_negative_floor(self):
        # Interior slabs: 72h (>48h), 30h (12-48h), 8h (4-12h), 3h (<4h before chart)
        _, b72 = self.service.book_ticket("C72", [Passenger(1, "A", 30, "Male")], "Station A", "Station L", "GENERAL", class_type="SL")
        fare = b72[0].fare  # 495.0
        self.assertEqual(self.service.cancel_ticket("C72", cancellation_time=self.dep - timedelta(hours=72))["total_refund"], round(fare * 0.75 - 60.0, 2))

        _, b30 = self.service.book_ticket("C30", [Passenger(2, "B", 30, "Male")], "Station A", "Station L", "GENERAL", class_type="SL")
        self.assertEqual(self.service.cancel_ticket("C30", cancellation_time=self.dep - timedelta(hours=30))["total_refund"], round(fare * 0.50 - 60.0, 2))

        _, b8 = self.service.book_ticket("C8", [Passenger(3, "C", 30, "Male")], "Station A", "Station L", "GENERAL", class_type="SL")
        self.assertEqual(self.service.cancel_ticket("C8", cancellation_time=self.dep - timedelta(hours=8))["total_refund"], round(fare * 0.25 - 60.0, 2))

        _, b3 = self.service.book_ticket("C3", [Passenger(4, "D", 30, "Male")], "Station A", "Station L", "GENERAL", class_type="SL")
        self.assertEqual(self.service.cancel_ticket("C3", cancellation_time=self.dep - timedelta(hours=3))["total_refund"], 0.0)

        # Non-negative refund floor: short journey A->B (80 km) SL fare = 60.0 -> 25% = 15.0 - 60.0 min deduction -> clamped to 0.0
        _, b_short = self.service.book_ticket("CSHORT", [Passenger(5, "E", 30, "Male")], "Station A", "Station B", "GENERAL", class_type="SL")
        self.assertEqual(b_short[0].fare, 60.0)
        self.assertEqual(self.service.cancel_ticket("CSHORT", cancellation_time=self.dep - timedelta(hours=8))["total_refund"], 0.0)

        # WL cancellation at 29 mins rejected vs 30 mins allowed
        self.service.book_ticket("FG1", self._make_pax(10, 6), "Station A", "Station L", "GENERAL", class_type="SL")
        self.service.book_ticket("FG2", self._make_pax(16, 6), "Station A", "Station L", "GENERAL", class_type="SL")
        _, rw = self.service.book_ticket("RW", self._make_pax(22, 3), "Station A", "Station L", "GENERAL", class_type="SL")
        self.assertEqual(rw[2].status, "WL")

        with self.assertRaises(ValueError):
            self.service.cancel_ticket("RW", passenger_ids=[24], cancellation_time=self.dep - timedelta(minutes=29))

        out_wl = self.service.cancel_ticket("RW", passenger_ids=[24], cancellation_time=self.dep - timedelta(minutes=30))
        self.assertEqual(out_wl["total_refund"], fare - 60.0)

    def test_partial_cancellation_senior_with_two_seniors_stays_senior_until_last_removed(self):
        _, res = self.service.book_ticket(
            "SR_TWO",
            [
                Passenger(1, "SrMale", 60, "Male"),
                Passenger(2, "SrFemale", 58, "Female"),
                Passenger(3, "Adult", 30, "Male"),
            ],
            "Station A",
            "Station D",
            "SENIOR",
            class_type="SL",
        )
        # 250km SL: base=125, res=20 -> SrMale (40% off)=95, SrFemale (50% off)=82.5, Adult=145
        self.assertEqual([r.fare for r in res], [95.0, 82.5, 145.0])

        # Remove SrMale -> SrFemale(58) remains eligible so booking stays SENIOR!
        out1 = self.service.cancel_ticket("SR_TWO", passenger_ids=[1], cancellation_time=self.dep - timedelta(days=3))
        self.assertFalse(out1["quota_reverted_to_general"])
        self.assertEqual(out1["quota"], "SENIOR")
        self.assertEqual(res[1].fare, 82.5)

        # Now remove SrFemale (last eligible senior) -> booking reverts to GENERAL!
        out2 = self.service.cancel_ticket("SR_TWO", passenger_ids=[2], cancellation_time=self.dep - timedelta(days=3))
        self.assertTrue(out2["quota_reverted_to_general"])
        self.assertEqual(out2["quota"], "GENERAL")
        self.assertEqual(res[2].fare, 145.0)

    # ------------------------------------------------------------------
    # F. Segment-based berth reuse — BR-01
    # ------------------------------------------------------------------
    def test_segment_bitmask_boundaries_and_multi_hop_reuse(self):
        # Verify exact bitmasks across 12 stations (11 segments: bits 0..10)
        self.assertEqual(create_journey_mask(0, 1), 0b1)
        self.assertEqual(create_journey_mask(1, 2), 0b10)
        self.assertEqual(create_journey_mask(10, 11), 1 << 10)
        self.assertEqual(create_journey_mask(0, 11), (1 << 11) - 1)

        # Reuse single berth across A->B, B->E, E->L
        _, r1 = self.service.book_ticket("S1", [Passenger(1, "A", 25, "Male", "LOWER")], "Station A", "Station B", "GENERAL", class_type="SL")
        _, r2 = self.service.book_ticket("S2", [Passenger(2, "B", 25, "Male", "LOWER")], "Station B", "Station E", "GENERAL", class_type="SL")
        _, r3 = self.service.book_ticket("S3", [Passenger(3, "C", 25, "Male", "LOWER")], "Station E", "Station L", "GENERAL", class_type="SL")
        self.assertEqual(r1[0].berth_id, r2[0].berth_id)
        self.assertEqual(r2[0].berth_id, r3[0].berth_id)

        # Verify bitmask on that berth is full 11 bits (2047)
        berth = next(b for b in self.train.coaches[0].berths if b.berth_id == r1[0].berth_id)
        self.assertEqual(berth.occupancy_mask, (1 << 11) - 1)

        # Same station and reverse direction rejected
        with self.assertRaises(ValueError):
            self.service.book_ticket("SAME", [Passenger(4, "D", 25, "Male")], "Station C", "Station C", "GENERAL", class_type="SL")
        with self.assertRaises(ValueError):
            self.service.book_ticket("REV", [Passenger(5, "E", 25, "Male")], "Station F", "Station C", "GENERAL", class_type="SL")

    # ------------------------------------------------------------------
    # G. Quota rules — BR-04 and BR-05
    # ------------------------------------------------------------------
    def test_senior_eligibility_boundaries_and_ladies_acceptance(self):
        # 59M + 57F ineligible
        with self.assertRaises(ValueError):
            self.service.book_ticket(
                "SR_INELIG",
                [Passenger(1, "M59", 59, "Male"), Passenger(2, "F57", 57, "Female")],
                "Station A",
                "Station D",
                "SENIOR",
                class_type="SL",
            )

        # 60M + 58F + 25M all in SENIOR quota: 60M gets 40% off base, 58F gets 50% off base, 25M gets 0%
        _, sr_res = self.service.book_ticket(
            "SR_MIX",
            [
                Passenger(3, "M60", 60, "Male"),
                Passenger(4, "F58", 58, "Female"),
                Passenger(5, "M25", 25, "Male"),
            ],
            "Station A",
            "Station D",
            "SENIOR",
            class_type="SL",
        )
        self.assertEqual(sr_res[0].fare_breakdown.concession, 50.0)   # 40% of 125
        self.assertEqual(sr_res[1].fare_breakdown.concession, 62.5)   # 50% of 125
        self.assertEqual(sr_res[2].fare_breakdown.concession, 0.0)

        # LADIES accepts all-female booking
        _, ladies_res = self.service.book_ticket(
            "LAD_OK",
            [Passenger(6, "Ana", 24, "Female"), Passenger(7, "Dia", 50, "Female")],
            "Station A",
            "Station D",
            "LADIES",
            class_type="3A",
        )
        self.assertTrue(all(r.status == "CNF" for r in ladies_res))

    # ------------------------------------------------------------------
    # Infant CNF status documentation (DL-14)
    # ------------------------------------------------------------------
    def test_infant_cnf_status_without_berth_excluded_from_coach_chart(self):
        # Per DL-14, an infant (<5) has status="CNF" (ticket-confirmed without a berth) and fare=0.0,
        # and does not appear as a berth occupant in the finalized coach chart.
        _, res = self.service.book_ticket(
            "INF_CHART",
            [Passenger(1, "Parent", 32, "Male"), Passenger(2, "Infant", 3, "Female")],
            "Station A",
            "Station D",
            "GENERAL",
            class_type="SL",
        )
        infant_res = res[1]
        self.assertEqual(infant_res.status, "CNF")
        self.assertTrue(infant_res.is_infant)
        self.assertIsNone(infant_res.berth_id)
        self.assertIsNone(infant_res.coach_id)
        self.assertEqual(infant_res.fare, 0.0)

        chart = self.service.prepare_chart(current_time=self.dep - timedelta(hours=2))
        chart_pids = {
            occ["passenger_id"]
            for coach_berths in chart.coach_charts.values()
            for berth_entry in coach_berths
            for occ in berth_entry["occupants"]
        }
        self.assertIn(1, chart_pids)
        self.assertNotIn(2, chart_pids)



if __name__ == "__main__":
    unittest.main()
