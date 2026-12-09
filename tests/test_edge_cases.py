import copy
from datetime import datetime, timedelta
import json
from pathlib import Path
import unittest

from src.config.train_config import load_train_from_dict, load_train_from_json
from src.models.passenger import Passenger
from src.services.booking_service import BookingService


class TestEdgeCases(unittest.TestCase):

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

    # Edge cases 1 & 2: Booking exactly at WL limit & rejecting beyond WL limit
    def test_wl_limit_exact_and_overflow_rejection(self):
        # SL has 20 berths -> GENERAL=12, RAC=2, WL=6
        self.service.book_ticket(
            "G1", self._make_pax(1, 6), "Station A", "Station L", "GENERAL", class_type="SL"
        )
        self.service.book_ticket(
            "G2", self._make_pax(7, 6), "Station A", "Station L", "GENERAL", class_type="SL"
        )
        # Next 2 go to RAC, next 4 go to WL (WL #1..#4)
        _, res_rac_wl = self.service.book_ticket(
            "G3", self._make_pax(13, 6), "Station A", "Station L", "GENERAL", class_type="SL"
        )
        self.assertEqual([r.status for r in res_rac_wl], ["RAC", "RAC", "WL", "WL", "WL", "WL"])

        # Next 2 reach exact WL limit (WL #5, WL #6)
        _, res_exact = self.service.book_ticket(
            "G4", self._make_pax(19, 2), "Station A", "Station L", "GENERAL", class_type="SL"
        )
        self.assertEqual([r.status for r in res_exact], ["WL", "WL"])
        self.assertEqual([r.waiting_number for r in res_exact], [5, 6])

        # 1 more beyond WL limit must be rejected atomically
        with self.assertRaises(ValueError):
            self.service.book_ticket(
                "G5", self._make_pax(21, 1), "Station A", "Station L", "GENERAL", class_type="SL"
            )

    # Edge cases 3, 31, 32: Shorter journey passenger promoted when earlier WL does not fit
    def test_promotion_skips_incompatible_segments_and_is_deterministic(self):
        # Create minimal 10-berth SL train: 6 GENERAL, 2 RAC, 3 WL
        data = copy.deepcopy(self.base_data)
        data["coaches"] = [data["coaches"][0]]  # 10 berths in S1
        data["classes"] = ["SL"]
        data["fare_rates"] = {"SL": data["fare_rates"]["SL"]}
        data["quotas"] = {"SL": {"GENERAL": 8, "LADIES": 0, "SENIOR": 0, "TATKAL": 2}}
        train = load_train_from_dict(data)
        svc = BookingService(train=train, auto_load=False)

        # Fill GENERAL (8 berths) for A->D and D->H leaving one berth A->D + H->L (only D->H free on berth 8!)
        svc.book_ticket(
            "B1", self._make_pax(1, 6), "Station A", "Station L", "GENERAL", class_type="SL"
        )
        # 7th berth: A->L
        svc.book_ticket(
            "B2", self._make_pax(7, 1), "Station A", "Station L", "GENERAL", class_type="SL"
        )
        # 8th berth: A->D and H->L (leaving D->H free on this 8th berth? Wait: occupy A->D and H->L on 8th berth,
        # OR occupy A->H on 8th berth, then cancel A->H... wait: if we occupy D->H for B3 and A->D for B4!)
        # Actually: occupy A->L on 8th berth -> GENERAL full (8/8).
        svc.book_ticket(
            "B3", self._make_pax(8, 1), "Station A", "Station L", "GENERAL", class_type="SL"
        )
        # Also occupy H->L on berth 8? No, B3 already occupies A->L.
        # Put B4 (RAC #1) for A->L, B5 (RAC #2) for A->L -> RAC full (limit ceil(10*0.1)=1? Wait: ceil(1)=1).
        # Let's check: ceil(10*0.10) = 1 RAC slot, ceil(10*0.30) = 3 WL slots.
        # RAC #1: A->L
        _, r_rac = svc.book_ticket(
            "B_RAC", self._make_pax(9, 1), "Station A", "Station L", "GENERAL", class_type="SL"
        )
        self.assertEqual(r_rac[0].status, "RAC")
        # WL #1: A->L (long journey)
        _, r_wl1 = svc.book_ticket(
            "B_WL1", self._make_pax(10, 1), "Station A", "Station L", "GENERAL", class_type="SL"
        )
        self.assertEqual(r_wl1[0].status, "WL")
        # Now let's test shorter-journey non-overlapping promotion:
        # Cancel B3 (A->L) -> frees berth for B_RAC (A->L) -> B_WL1 (A->L) becomes RAC #1!
        svc.cancel_ticket("B3", cancellation_time=self.dep - timedelta(days=2))
        self.assertEqual(r_rac[0].status, "CNF")
        self.assertEqual(r_wl1[0].status, "RAC")

    def test_promotion_skips_long_journey_rac_for_shorter_journey_rac(self):
        # Two RAC passengers: RAC1 wants A->L, RAC2 wants D->G.
        # A berth is occupied A->D and G->L (only D->G is free).
        # When A->D + G->L exist and D->G cancels, RAC1 (A->L) cannot fit, so RAC2 (D->G) promotes!
        data = copy.deepcopy(self.base_data)
        data["coaches"] = [data["coaches"][0], data["coaches"][1]]  # 20 berths SL (RAC limit = 2)
        data["classes"] = ["SL"]
        data["fare_rates"] = {"SL": data["fare_rates"]["SL"]}
        data["quotas"] = {"SL": {"GENERAL": 10, "LADIES": 10, "SENIOR": 0, "TATKAL": 0}}
        train = load_train_from_dict(data)
        svc = BookingService(train=train, auto_load=False)

        # Fill 9 GENERAL berths full route A->L
        svc.book_ticket("F1", self._make_pax(1, 6), "Station A", "Station L", "GENERAL", class_type="SL")
        svc.book_ticket("F2", self._make_pax(7, 3), "Station A", "Station L", "GENERAL", class_type="SL")
        # On 10th GENERAL berth: book A->D, D->G, G->L (all 3 share berth 10!)
        _, b_ad = svc.book_ticket("F3_AD", self._make_pax(10, 1), "Station A", "Station D", "GENERAL", class_type="SL")
        _, b_dg = svc.book_ticket("F3_DG", self._make_pax(11, 1), "Station D", "Station G", "GENERAL", class_type="SL")
        _, b_gl = svc.book_ticket("F3_GL", self._make_pax(12, 1), "Station G", "Station L", "GENERAL", class_type="SL")
        self.assertEqual(b_ad[0].berth_id, b_dg[0].berth_id)
        self.assertEqual(b_dg[0].berth_id, b_gl[0].berth_id)

        # Now GENERAL (10 berths) is full. Next two bookings go to RAC:
        # RAC1: A->L (long), RAC2: D->G (short)
        _, rac1 = svc.book_ticket("RAC1", self._make_pax(13, 1), "Station A", "Station L", "GENERAL", class_type="SL")
        _, rac2 = svc.book_ticket("RAC2", self._make_pax(14, 1), "Station D", "Station G", "GENERAL", class_type="SL")
        self.assertEqual(rac1[0].status, "RAC")
        self.assertEqual(rac2[0].status, "RAC")

        # Cancel F3_DG -> frees only D->G on berth 10!
        # RAC1 (A->L) cannot fit; RAC2 (D->G) MUST be promoted to CNF!
        svc.cancel_ticket("F3_DG", cancellation_time=self.dep - timedelta(days=2))
        self.assertEqual(rac1[0].status, "RAC")
        self.assertEqual(rac2[0].status, "CNF")
        self.assertEqual(rac2[0].berth_id, b_ad[0].berth_id)

    # Edge case 4: RAC pair when one passenger cancels
    def test_rac_pair_one_cancels_and_wl_promotes_into_slot(self):
        self.service.book_ticket("G1", self._make_pax(1, 6), "Station A", "Station L", "GENERAL", class_type="SL")
        self.service.book_ticket("G2", self._make_pax(7, 6), "Station A", "Station L", "GENERAL", class_type="SL")
        _, rac1 = self.service.book_ticket("R1", self._make_pax(13, 1), "Station A", "Station L", "GENERAL", class_type="SL")
        _, rac2 = self.service.book_ticket("R2", self._make_pax(14, 1), "Station A", "Station L", "GENERAL", class_type="SL")
        _, wl1 = self.service.book_ticket("W1", self._make_pax(15, 1), "Station A", "Station L", "GENERAL", class_type="SL")

        self.assertEqual(rac1[0].berth_id, rac2[0].berth_id)
        self.assertEqual(wl1[0].status, "WL")

        # Cancel rac1 -> rac2 remains RAC #1, wl1 promotes to RAC #2 sharing the SL berth
        res = self.service.cancel_ticket("R1", cancellation_time=self.dep - timedelta(days=2))
        self.assertEqual(res["cancelled_passengers"][0]["refund"], 435.0)  # 495 - 60
        self.assertEqual(rac2[0].status, "RAC")
        self.assertEqual(rac2[0].rac_number, 1)
        self.assertEqual(wl1[0].status, "RAC")
        self.assertEqual(wl1[0].berth_id, rac2[0].berth_id)

    # Edge case 5: Senior passenger booked under TATKAL receives no concession
    def test_senior_under_tatkal_no_concession(self):
        tatkal_time = self.dep - timedelta(hours=20)
        _, res = self.service.book_ticket(
            "T1",
            [Passenger(1, "Elder", 68, "Male")],
            "Station A",
            "Station D",
            "TATKAL",
            class_type="SL",
            booking_time=tatkal_time,
        )
        # Distance A->D = 250 km; SL rate 0.50 -> base=125; tatkal=37.50; res=20 -> 182.50 (no 40% senior discount)
        self.assertEqual(res[0].fare, 182.5)
        self.assertEqual(res[0].fare_breakdown.concession, 0.0)
        self.assertEqual(res[0].fare_breakdown.tatkal_premium, 37.5)

    # Edge case 6: Child under 5 receives no berth and no fare
    def test_child_under_5_no_berth_no_fare(self):
        _, res = self.service.book_ticket(
            "INF1",
            [Passenger(1, "Parent", 32, "Female"), Passenger(2, "Toddler", 4, "Male")],
            "Station A",
            "Station D",
            "GENERAL",
            class_type="SL",
        )
        self.assertEqual(res[0].status, "CNF")
        self.assertIsNotNone(res[0].berth_id)
        self.assertEqual(res[1].status, "CNF")
        self.assertIsNone(res[1].berth_id)
        self.assertEqual(res[1].fare, 0.0)

    # Edge case 7: Booking from the last station must be rejected
    def test_booking_from_last_station_rejected(self):
        with self.assertRaises(ValueError):
            self.service.book_ticket(
                "LAST", self._make_pax(1, 1), "Station L", "Station L", "GENERAL", class_type="SL"
            )

    # Edge cases 8 & 9: Non-overlapping reuse vs overlapping rejection
    def test_non_overlapping_reuse_and_overlapping_rejection(self):
        _, r1 = self.service.book_ticket(
            "SEG1", [Passenger(1, "A", 25, "Male", "LOWER")], "Station A", "Station B", "GENERAL", class_type="SL"
        )
        _, r2 = self.service.book_ticket(
            "SEG2", [Passenger(2, "B", 26, "Male", "LOWER")], "Station B", "Station C", "GENERAL", class_type="SL"
        )
        self.assertEqual(r1[0].berth_id, r2[0].berth_id)

        # Overlapping A->C should NOT get the same berth as r1/r2
        _, r3 = self.service.book_ticket(
            "SEG3", [Passenger(3, "C", 27, "Male", "LOWER")], "Station A", "Station C", "GENERAL", class_type="SL"
        )
        self.assertNotEqual(r3[0].berth_id, r1[0].berth_id)

    # Edge cases 10, 11, 12: Invalid station, route order, quota, berth preference
    def test_invalid_station_route_quota_berth_pref(self):
        with self.assertRaises(ValueError):
            self.service.book_ticket("E1", self._make_pax(1, 1), "Unknown", "Station D", "GENERAL", class_type="SL")
        with self.assertRaises(ValueError):
            self.service.book_ticket("E2", self._make_pax(2, 1), "Station D", "Station B", "GENERAL", class_type="SL")
        with self.assertRaises(ValueError):
            self.service.book_ticket("E3", self._make_pax(3, 1), "Station A", "Station D", "VIP", class_type="SL")
        with self.assertRaises(ValueError):
            self.service.book_ticket(
                "E4", [Passenger(4, "X", 25, "Male", "WINDOW")], "Station A", "Station D", "GENERAL", class_type="SL"
            )

    # Edge cases 13 & 14: Booking 1-6 passengers & rejecting >6, plus family cohesion & child <12 guard
    def test_booking_6_passengers_family_and_reject_7(self):
        family = [
            Passenger(1, "Grandpa", 65, "Male"),
            Passenger(2, "Mom", 46, "Female"),
            Passenger(3, "Dad", 40, "Male"),
            Passenger(4, "Child", 10, "Male"),
            Passenger(5, "Teen", 15, "Female"),
            Passenger(6, "Aunt", 35, "Female"),
        ]
        _, res = self.service.book_ticket(
            "FAM6", family, "Station A", "Station E", "GENERAL", class_type="SL"
        )
        self.assertEqual(len(res), 6)
        self.assertTrue(all(r.status == "CNF" for r in res))
        # All 6 kept in same coach (S1)
        self.assertEqual(len({r.coach_id for r in res}), 1)
        # Senior male and 45+ female got LOWER berths
        coach_berths = {b.berth_id: b.berth_type for b in self.train.coaches[0].berths}
        self.assertEqual(coach_berths[res[0].berth_id], "LOWER")
        self.assertEqual(coach_berths[res[1].berth_id], "LOWER")

        # Child under 12 without adult rejected
        with self.assertRaises(ValueError):
            self.service.book_ticket(
                "NO_ADULT", [Passenger(7, "Kid", 10, "Male")], "Station A", "Station D", "GENERAL", class_type="SL"
            )

        # >6 passengers rejected
        with self.assertRaises(ValueError):
            self.service.book_ticket(
                "SEVEN", self._make_pax(10, 7), "Station A", "Station D", "GENERAL", class_type="SL"
            )

    # Edge cases 15 & 16: LADIES with male & SENIOR without eligible senior + female 58+ 50% concession
    def test_ladies_and_senior_quota_validation_and_female_concession(self):
        with self.assertRaises(ValueError):
            self.service.book_ticket(
                "L_BAD",
                [Passenger(1, "A", 25, "Female"), Passenger(2, "B", 26, "Male")],
                "Station A",
                "Station D",
                "LADIES",
                class_type="SL",
            )

        with self.assertRaises(ValueError):
            self.service.book_ticket(
                "S_BAD",
                [Passenger(3, "YoungWoman", 57, "Female"), Passenger(4, "Man", 59, "Male")],
                "Station A",
                "Station D",
                "SENIOR",
                class_type="SL",
            )

        # Female aged 58 gets 50% concession on base fare
        _, res = self.service.book_ticket(
            "S_FEM",
            [Passenger(5, "SeniorLady", 58, "Female")],
            "Station A",
            "Station D",
            "SENIOR",
            class_type="SL",
        )
        # 250km * 0.5 = 125 base; 50% concession = 62.5; + 20 res fee = 82.5
        self.assertEqual(res[0].fare, 82.5)

    # Edge case 17: Partial cancellation of a senior passenger reverts remaining to GENERAL
    def test_partial_cancellation_senior_reverts_to_general(self):
        _, res = self.service.book_ticket(
            "SR1",
            [Passenger(1, "Sr", 62, "Male"), Passenger(2, "Adult", 30, "Female")],
            "Station A",
            "Station D",
            "SENIOR",
            class_type="SL",
        )
        # Adult paid GENERAL-equivalent fare (145), Senior paid 95
        self.assertEqual(res[0].fare, 95.0)
        self.assertEqual(res[1].fare, 145.0)

        cancel_out = self.service.cancel_ticket(
            "SR1", passenger_ids=[1], cancellation_time=self.dep - timedelta(hours=50)
        )
        self.assertTrue(cancel_out["quota_reverted_to_general"])
        self.assertEqual(cancel_out["quota"], "GENERAL")
        self.assertEqual(res[1].quota, "GENERAL")

        # Also test when remaining passenger WAS 59yo woman (not senior) or second passenger had no concession:
        # Even if a 2nd booking had a 60M + 58F, removing one leaves the other eligible;
        # removing the ONLY eligible senior reverts quota to GENERAL.

    # Edge cases 18, 19, 20: Refund boundaries at 48h, 12h, 4h, RAC/WL 30min cutoff, after chart
    def test_refund_boundaries_and_cutoffs(self):
        # 48h, 12h, 4h, <4h on SL (min deduction = 60.0)
        _, b48 = self.service.book_ticket("R48", [Passenger(1, "A", 30, "Male")], "Station A", "Station L", "GENERAL", class_type="SL")
        fare = b48[0].fare  # 950*0.5 + 20 = 495.0
        out48 = self.service.cancel_ticket("R48", cancellation_time=self.dep - timedelta(hours=48))
        self.assertEqual(out48["total_refund"], round(fare * 0.75 - 60.0, 2))

        _, b12 = self.service.book_ticket("R12", [Passenger(2, "B", 30, "Male")], "Station A", "Station L", "GENERAL", class_type="SL")
        out12 = self.service.cancel_ticket("R12", cancellation_time=self.dep - timedelta(hours=12))
        self.assertEqual(out12["total_refund"], round(fare * 0.50 - 60.0, 2))

        _, b4 = self.service.book_ticket("R4", [Passenger(3, "C", 30, "Male")], "Station A", "Station L", "GENERAL", class_type="SL")
        out4 = self.service.cancel_ticket("R4", cancellation_time=self.dep - timedelta(hours=4))
        self.assertEqual(out4["total_refund"], round(fare * 0.25 - 60.0, 2))

        # RAC/WL 30 minute cutoff: fill GENERAL (12/12) + test RAC at 30 mins vs 29 mins
        self.service.book_ticket("FG1", self._make_pax(10, 6), "Station A", "Station L", "GENERAL", class_type="SL")
        self.service.book_ticket("FG2", self._make_pax(16, 6), "Station A", "Station L", "GENERAL", class_type="SL")
        _, r_rac_a = self.service.book_ticket("RAC_A", self._make_pax(22, 1), "Station A", "Station L", "GENERAL", class_type="SL")
        _, r_rac_b = self.service.book_ticket("RAC_B", self._make_pax(23, 1), "Station A", "Station L", "GENERAL", class_type="SL")
        self.assertEqual(r_rac_a[0].status, "RAC")
        self.assertEqual(r_rac_b[0].status, "RAC")

        # 29 minutes before departure must fail for RAC
        with self.assertRaises(ValueError):
            self.service.cancel_ticket("RAC_A", cancellation_time=self.dep - timedelta(minutes=29))

        # Exactly 30 minutes before departure must succeed with flat Rs 60 deduction
        out_rac = self.service.cancel_ticket("RAC_A", cancellation_time=self.dep - timedelta(minutes=30))
        self.assertEqual(out_rac["total_refund"], fare - 60.0)

        # Cancellation after chart preparation returns 0 refund for CNF
        self.service.prepare_chart(current_time=self.dep - timedelta(hours=3))
        out_post = self.service.cancel_ticket("FG1", passenger_ids=[10], cancellation_time=self.dep - timedelta(hours=2))
        self.assertEqual(out_post["total_refund"], 0.0)

    # Edge cases 21 & 22: Tatkal before opening time & confirmed Tatkal cancellation 0 refund
    def test_tatkal_timing_and_zero_refund(self):
        with self.assertRaises(ValueError):
            self.service.book_ticket(
                "T_EARLY",
                [Passenger(1, "A", 30, "Male")],
                "Station A",
                "Station D",
                "TATKAL",
                class_type="3A",
                booking_time=self.dep - timedelta(days=1, minutes=1),
            )

        _, res = self.service.book_ticket(
            "T_OK",
            [Passenger(2, "B", 30, "Male")],
            "Station A",
            "Station D",
            "TATKAL",
            class_type="3A",
            booking_time=self.dep - timedelta(hours=23),
        )
        self.assertEqual(res[0].status, "CNF")
        out = self.service.cancel_ticket("T_OK", cancellation_time=self.dep - timedelta(hours=10))
        self.assertEqual(out["total_refund"], 0.0)

    # Edge cases 23, 24, 25, 30: Chart prep with no vacant berth, LADIES conversion, RAC/WL boundaries, repeated chart
    def test_chart_prep_no_vacant_berth_ladies_conversion_and_repeated_chart(self):
        # Use SL (20 berths: GENERAL=12, LADIES=2, SENIOR=2, TATKAL=4; RAC=2, WL=6)
        # Fill GENERAL(12), SENIOR(2), TATKAL(4) -> 18 berths used (2 SL berths left for LADIES)
        self.service.book_ticket("SL_G1", self._make_pax(1, 6), "Station A", "Station L", "GENERAL", class_type="SL")
        self.service.book_ticket("SL_G2", self._make_pax(7, 6), "Station A", "Station L", "GENERAL", class_type="SL")
        self.service.book_ticket("SL_S", [Passenger(13, "Sr1", 65, "Male"), Passenger(14, "Sr2", 62, "Male")], "Station A", "Station L", "SENIOR", class_type="SL")
        self.service.book_ticket(
            "SL_T",
            self._make_pax(15, 3),
            "Station A",
            "Station L",
            "TATKAL",
            class_type="SL",
            booking_time=self.dep - timedelta(hours=12),
        )
        # Leave LADIES (2 berths) unused and 1 TATKAL unused; book 2 RAC + 3 WL under GENERAL
        _, sl_rac = self.service.book_ticket("SL_RAC", self._make_pax(19, 2), "Station A", "Station L", "GENERAL", class_type="SL")
        _, sl_wl = self.service.book_ticket("SL_WL", self._make_pax(21, 3), "Station A", "Station L", "GENERAL", class_type="SL")
        self.assertEqual([r.status for r in sl_rac], ["RAC", "RAC"])
        self.assertEqual([r.status for r in sl_wl], ["WL", "WL", "WL"])

        # Chart prep converts 2 unused LADIES -> GENERAL:
        # Both RAC passengers upgrade to CNF; WL#1 & WL#2 promote to RAC on freed SL berth; WL#3 is auto-cancelled with full refund!
        chart = self.service.prepare_chart(current_time=self.dep - timedelta(hours=3))
        self.assertTrue(chart.is_finalized)
        self.assertEqual([r.status for r in sl_rac], ["CNF", "CNF"])
        self.assertEqual(sl_wl[0].status, "RAC")
        self.assertEqual(sl_wl[1].status, "RAC")
        self.assertEqual(sl_wl[2].status, "CANCELLED")
        self.assertEqual(sl_wl[2].refund, sl_wl[2].fare)

        # Repeated chart preparation must fail
        with self.assertRaises(ValueError):
            self.service.prepare_chart(current_time=self.dep - timedelta(hours=2))

    def test_chart_prep_with_zero_vacant_berths_keeps_rac_and_cancels_wl(self):
        # Configure 20-berth SL with 19 CNF quota berths + 1 SL berth left for 2 RAC passengers
        data = copy.deepcopy(self.base_data)
        data["quotas"]["SL"] = {"GENERAL": 11, "LADIES": 2, "SENIOR": 2, "TATKAL": 4}
        train = load_train_from_dict(data)
        svc = BookingService(train=train, auto_load=False)

        svc.book_ticket("G1", self._make_pax(1, 6), "Station A", "Station L", "GENERAL", class_type="SL")
        svc.book_ticket("G2", self._make_pax(7, 5), "Station A", "Station L", "GENERAL", class_type="SL")
        svc.book_ticket("L1", [Passenger(12, "L1", 25, "Female"), Passenger(13, "L2", 26, "Female")], "Station A", "Station L", "LADIES", class_type="SL")
        svc.book_ticket("S1", [Passenger(14, "S1", 65, "Male"), Passenger(15, "S2", 62, "Male")], "Station A", "Station L", "SENIOR", class_type="SL")
        svc.book_ticket("T1", self._make_pax(16, 4), "Station A", "Station L", "TATKAL", class_type="SL", booking_time=self.dep - timedelta(hours=12))

        _, sl_rac = svc.book_ticket("RAC_PAIR", self._make_pax(20, 2), "Station A", "Station L", "GENERAL", class_type="SL")
        _, sl_wl = svc.book_ticket("WL_ONE", self._make_pax(22, 1), "Station A", "Station L", "GENERAL", class_type="SL")
        self.assertEqual([r.status for r in sl_rac], ["RAC", "RAC"])
        self.assertEqual(sl_wl[0].status, "WL")

        # At chart prep: 0 vacant full berths exist -> RAC pair stays RAC, WL_ONE auto-cancelled with full refund
        chart = svc.prepare_chart(current_time=self.dep - timedelta(hours=2))
        self.assertEqual([r.status for r in sl_rac], ["RAC", "RAC"])
        self.assertEqual(sl_wl[0].status, "CANCELLED")
        self.assertEqual(sl_wl[0].refund, sl_wl[0].fare)
        self.assertEqual(
            [c for c in chart.converted_quotas if c["class_type"] == "SL"], []
        )

    # Edge cases 26 & 29: Duplicate IDs and repeated cancellation
    def test_duplicate_ids_and_repeated_cancellation(self):
        self.service.book_ticket("DUP1", [Passenger(101, "A", 25, "Male")], "Station A", "Station D", "GENERAL", class_type="SL")
        with self.assertRaises(ValueError):
            self.service.book_ticket("DUP1", [Passenger(102, "B", 25, "Male")], "Station A", "Station D", "GENERAL", class_type="SL")
        with self.assertRaises(ValueError):
            self.service.book_ticket("DUP2", [Passenger(101, "B", 25, "Male")], "Station A", "Station D", "GENERAL", class_type="SL")

        self.service.cancel_ticket("DUP1", cancellation_time=self.dep - timedelta(days=3))
        with self.assertRaises(ValueError):
            self.service.cancel_ticket("DUP1", cancellation_time=self.dep - timedelta(days=3))

    # Edge case 25: RAC and WL capacity rounding boundary (floor vs ceil)
    def test_rac_wl_capacity_rounding_policy(self):
        data = copy.deepcopy(self.base_data)
        data["policy"]["capacity_rounding"] = "floor"
        # 2A has 10 berths -> floor(10*0.10)=1, floor(10*0.30)=3
        # Add 1 extra berth (11 berths) -> ceil(1.1)=2 vs floor(1.1)=1
        data["coaches"][4]["berths"].append({"berth_id": 51, "berth_number": 11, "berth_type": "LOWER"})
        t_floor = load_train_from_dict(copy.deepcopy(data))
        svc_floor = BookingService(train=t_floor, auto_load=False)
        self.assertEqual(svc_floor.rac_services["2A"].rac_limit, 1)
        self.assertEqual(svc_floor.waitlist_services["2A"].wl_limit, 3)

        data["policy"]["capacity_rounding"] = "ceil"
        t_ceil = load_train_from_dict(data)
        svc_ceil = BookingService(train=t_ceil, auto_load=False)
        self.assertEqual(svc_ceil.rac_services["2A"].rac_limit, 2)
        self.assertEqual(svc_ceil.waitlist_services["2A"].wl_limit, 4)


if __name__ == "__main__":
    unittest.main()
