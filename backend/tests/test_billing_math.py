from datetime import date
from unittest import TestCase

from app.services.billing import bill_summary, gross_budget_limit


class BillingMathTest(TestCase):
    def test_discount_by_business_day_and_membership(self):
        tuesday = date(2026, 11, 24)
        wednesday = date(2026, 11, 25)
        cases = (
            (None, tuesday, "GUEST_TUESDAY", 9000),
            (None, wednesday, "GUEST_STANDARD", 10000),
            (1, tuesday, "MEMBER_TUESDAY", 7900),
            (1, wednesday, "MEMBER", 8800),
        )
        for member_id, business_date, kind, payable in cases:
            with self.subTest(kind=kind):
                session = {"member_id": member_id, "business_date": business_date}
                bill = bill_summary(session, 10000)
                self.assertEqual(bill["discount_kind"], kind)
                self.assertEqual(bill["payable_fen"], payable)
                self.assertEqual(bill["subtotal_fen"], bill["payable_fen"] + bill["discount_fen"])

    def test_budget_limit_matches_integer_half_up_rounding(self):
        sessions = (
            {"member_id": None, "business_date": date(2026, 11, 24)},
            {"member_id": 1, "business_date": date(2026, 11, 24)},
            {"member_id": 1, "business_date": date(2026, 11, 25)},
            {"member_id": None, "business_date": date(2026, 11, 25)},
        )
        self.assertEqual(bill_summary(sessions[0], 5)["payable_fen"], 5)
        self.assertEqual(bill_summary(sessions[1], 50)["payable_fen"], 40)
        for session in sessions:
            for budget in range(301):
                limit = gross_budget_limit(session, budget)
                self.assertLessEqual(bill_summary(session, limit)["payable_fen"], budget)
                self.assertGreater(bill_summary(session, limit + 1)["payable_fen"], budget)
