
"""Calculate subject and site payments."""

from datetime import date
from .models import Visit


def subject_visit_payment(visit: Visit, protocol: dict) -> float:
    if visit.visit_status not in ("IN_WINDOW", "OUT_OF_WINDOW"):
        return 0.0
    day = int(visit.visit_name.replace("Day ", "").replace("EOS", "168"))
    rules = protocol["payment_rules"]
    if day in (7, 14, 28):
        return float(rules["subject_visit_7_28"])
    if day in (56, 84, 168):
        if day == 168:
            return float(rules["subject_eos"])
        return float(rules["subject_visit_56_168"])
    return 0.0


def travel_reimbursement(distance_km: float, protocol: dict) -> float:
    rules = protocol["payment_rules"]
    amount = distance_km * rules["travel_per_km"]
    return min(amount, rules["travel_max_per_visit"])


def calculate_subject_payment(visit: Visit, protocol: dict) -> float:
    base = subject_visit_payment(visit, protocol)
    if base == 0:
        return 0.0
    return base + travel_reimbursement(visit.distance_km, protocol)


def calculate_site_visit_payment(visit: Visit, protocol: dict) -> float:
    if not visit.sdv_verified or visit.visit_status == "MISSED":
        return 0.0
    rules = protocol["payment_rules"]
    if visit.visit_name == "EOS":
        amount = rules["site_eos"]
    elif visit.visit_name.startswith("Day"):
        amount = rules["site_follow_up"]
    else:
        return 0.0
    if visit.visit_status == "OUT_OF_WINDOW":
        amount *= 0.80
    return float(amount)


def apply_tds(amount: float, protocol: dict) -> float:
    percent = protocol["payment_rules"]["site_tds_percent"]
    return round(amount * (1 - percent / 100), 2)


def subject_tax_free_status(financial_year_total: float, protocol: dict) -> dict:
    limit = protocol["payment_rules"]["subject_annual_tax_free_limit"]
    return {
        "annual_total": financial_year_total,
        "tax_free_limit": limit,
        "requires_flag": financial_year_total > limit,
    }


def early_termination_payment(next_visit_name: str, protocol: dict) -> float:
    synthetic = Visit("SUB-X", next_visit_name, date.today(),
                      date.today(), "IN_WINDOW", True, 0)
    return subject_visit_payment(synthetic, protocol)


def holdback_amount(amount: float, unresolved_queries: int,
                    database_locked: bool, protocol: dict) -> tuple[float, float]:
    if database_locked or unresolved_queries > 0:
        return amount, 0.0
    percent = protocol["payment_rules"]["holdback_percent"] / 100
    held = round(amount * percent, 2)
    return round(amount - held, 2), held


def monthly_verified_total(visits: list[Visit], month: int, year: int,
                           protocol: dict) -> float:
    total = 0.0
    for visit in visits:
        if (visit.actual_date and visit.actual_date.year == year
                and visit.actual_date.month == month and visit.sdv_verified):
            total += calculate_subject_payment(visit, protocol)
    return total


def verify_payment(payment_records: list, visit: Visit,
                   protocol: dict) -> dict:
    payment_id = f"{visit.participant_id}-{visit.visit_name}"

    for record in payment_records:
        if record["payment_id"] == payment_id:
            return {"success": False, "message": "DUPLICATE_PAYMENT"}

    amount = calculate_subject_payment(visit, protocol)
    if amount <= 0:
        return {
            "success": False,
            "message": "INVALID_OR_INELIGIBLE_PAYMENT"
        }

    payment = {
        "payment_id": payment_id,
        "participant_id": visit.participant_id,
        "visit_name": visit.visit_name,
        "amount": amount,
        "status": "VERIFIED",
        "payment_date": date.today()
    }
    payment_records.append(payment)

    return {
        "success": True,
        "message": "PAYMENT_VERIFIED",
        "payment": payment
    }
