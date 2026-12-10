from datetime import date

from src.loaders import load_protocol
from src.models import Visit
from src.payments import (apply_tds, calculate_subject_payment,
                          calculate_site_visit_payment, monthly_verified_total,
                          travel_reimbursement, subject_tax_free_status,
                          early_termination_payment, holdback_amount)


def protocol():
    return load_protocol("data")


def visit(status="IN_WINDOW", name="Day 7", verified=True, distance=12,
          actual=date(2026, 1, 17)):
    return Visit("SUB-001", name, date(2026, 1, 17), actual,
                 status, verified, distance)


def test_subject_reimbursement():
    assert calculate_subject_payment(visit(distance=0), protocol()) == 1500
    assert calculate_subject_payment(visit(name="EOS", distance=0), protocol()) == 3000
    assert calculate_subject_payment(visit(status="MISSED", distance=0), protocol()) == 0


def test_travel_reimbursement_cap():
    assert travel_reimbursement(12, protocol()) == 120
    assert travel_reimbursement(100, protocol()) == 800


def test_site_payment_and_tds():
    assert calculate_site_visit_payment(visit(), protocol()) == 8000
    out = calculate_site_visit_payment(visit(status="OUT_OF_WINDOW"), protocol())
    assert out == 6400
    assert apply_tds(8000, protocol()) == 7200


def test_monthly_payment_verification():
    verified = visit(actual=date(2026, 1, 17), verified=True)
    unverified = visit(actual=date(2026, 1, 18), verified=False)
    assert monthly_verified_total([verified, unverified], 1, 2026, protocol()) == 1620


def test_subject_tax_flag_and_early_termination():
    assert subject_tax_free_status(50001, protocol())["requires_flag"] is True
    assert subject_tax_free_status(50000, protocol())["requires_flag"] is False
    assert early_termination_payment("Day 28", protocol()) == 1500


def test_payment_holdback():
    payable, held = holdback_amount(10000, 0, False, protocol())
    assert payable == 9000
    assert held == 1000
