from app.db import one


def discount_policy(session):
    tuesday = session["business_date"].weekday() == 1
    if session["member_id"] is None:
        return ("GUEST_TUESDAY", 90) if tuesday else ("GUEST_STANDARD", 100)
    if tuesday:
        return "MEMBER_TUESDAY", 79
    return "MEMBER", 88


def bill_summary(session, subtotal_fen):
    kind, percent = discount_policy(session)
    subtotal_fen = int(subtotal_fen)
    payable_fen = (subtotal_fen * percent + 50) // 100
    return {
        "subtotal_fen": subtotal_fen,
        "discount_fen": subtotal_fen - payable_fen,
        "payable_fen": payable_fen,
        "rate_percent": percent,
        "discount_kind": kind,
    }


def gross_budget_limit(session, budget_fen):
    _, percent = discount_policy(session)
    # Invert half-up rounding so the gross solver limit matches the payable budget.
    return (int(budget_fen) * 100 + 49) // percent


def paid_bill(db, sid):
    return one(db, """SELECT subtotal_fen,discount_fen,payable_fen,rate_percent,discount_kind
        FROM meal_payment WHERE session_id=%s""", (sid,))
