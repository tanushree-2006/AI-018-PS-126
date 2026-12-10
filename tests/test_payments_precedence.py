"""Tests for BR-08..BR-11 (Payments & Queries) and BR-12 (Precedence & E2E)."""

from datetime import date

from src.main import TrialEngine
from src.models import Query, QueryStatus, VisitStatus
from src.payments import process_site_payments, process_subject_payments
from src.randomisation import RandomisationAllocator
from src.screening import screen_subject
from src.visits import generate_visit_schedule, record_visit
from tests.conftest import make_subject


def test_br08_br09_br11_subject_and_site_payments_sdv_oow_holdback_tds(protocol, sites):
    subj = make_subject("S1", distance_km=100.0, consent_date=date(2026, 2, 1))
    screen_subject(subj, sites["S01"], sites, protocol, date(2026, 2, 2))
    RandomisationAllocator(protocol).randomise_subject(subj, sites["S01"], sites, date(2026, 2, 5))
    generate_visit_schedule(subj, protocol)

    # V1_D7: IN_WINDOW & SDV verified -> paid in 2026-02
    record_visit(subj, "V1_D7", date(2026, 2, 12), protocol, sdv_verified=True)
    # V2_D14: OUT_OF_WINDOW & SDV verified -> 80% site fee in 2026-02
    record_visit(subj, "V2_D14", date(2026, 2, 23), protocol, sdv_verified=True)
    # V3_D28: IN_WINDOW but NOT SDV verified -> rolls forward
    record_visit(subj, "V3_D28", date(2026, 2, 28), protocol, sdv_verified=False)

    fy_totals = {}
    subj_lines = process_subject_payments("2026-02", {"S1": subj}, protocol, fy_totals)
    assert len(subj_lines) == 2
    # Travel capped at ₹800/visit (100km * ₹10 = ₹1000 -> capped at ₹800)
    assert subj_lines[0].travel_amount == 800.0
    assert subj_lines[0].total_amount == 1500.0 + 800.0

    paid_screens = set()
    stmts = process_site_payments("2026-02", sites, {"S1": subj}, [], protocol, paid_screens)
    s01_stmt = next(s for s in stmts if s.site_id == "S01")
    # Gross visits: 4000 * 1.0 + 4000 * 0.8 = 7200; screening = 2500 -> gross = 9700
    assert s01_stmt.gross_visit_fees == 7200.0
    assert s01_stmt.screening_fees == 2500.0
    assert s01_stmt.holdback_amount == 970.0  # 10%
    assert s01_stmt.tds_amount == 873.0  # 10% of (9700 - 970 = 8730)
    assert s01_stmt.net_payable == 7857.0
    assert "S1:V3_D28" in s01_stmt.rolled_forward_visit_keys


def test_br10_query_ageing_deduction_and_withholding(protocol, sites):
    subj = make_subject("S1", consent_date=date(2026, 2, 1))
    screen_subject(subj, sites["S01"], sites, protocol, date(2026, 2, 2))
    RandomisationAllocator(protocol).randomise_subject(subj, sites["S01"], sites, date(2026, 2, 5))
    generate_visit_schedule(subj, protocol)
    record_visit(subj, "V1_D7", date(2026, 2, 12), protocol, sdv_verified=True)

    # 20 open queries opened on 2026-02-01 (>15 days overdue by 2026-02-28)
    queries = [
        Query(f"Q{i}", "S01", "S1", date(2026, 2, 1), QueryStatus.OPEN) for i in range(20)
    ]
    stmts = process_site_payments("2026-02", sites, {"S1": subj}, queries, protocol, set())
    s01 = next(s for s in stmts if s.site_id == "S01")
    assert s01.withheld is True
    assert s01.net_payable == 0.0
    assert s01.query_deductions == 20 * 500.0

    # Resolve 11 queries -> 9 open (<10) -> withholding released in 2026-03
    for q in queries[:11]:
        q.status = QueryStatus.RESOLVED
        q.resolved_date = date(2026, 3, 5)

    stmts_mar = process_site_payments("2026-03", sites, {"S1": subj}, queries, protocol, set())
    s01_mar = next(s for s in stmts_mar if s.site_id == "S01")
    assert s01_mar.withheld is False
    assert s01_mar.net_payable > 0.0


def test_br11_fy_50000_flag(protocol, sites):
    protocol.subject_fy_flag_threshold = 2000.0
    subj = make_subject("S1", distance_km=50.0, consent_date=date(2026, 2, 1))
    screen_subject(subj, sites["S01"], sites, protocol, date(2026, 2, 2))
    RandomisationAllocator(protocol).randomise_subject(subj, sites["S01"], sites, date(2026, 2, 5))
    generate_visit_schedule(subj, protocol)
    record_visit(subj, "V1_D7", date(2026, 2, 12), protocol, sdv_verified=True)

    fy_totals = {}
    lines = process_subject_payments("2026-02", {"S1": subj}, protocol, fy_totals)
    assert lines[0].total_amount == 2000.0
    assert lines[0].fy_threshold_flagged is False

    record_visit(subj, "V2_D14", date(2026, 2, 19), protocol, sdv_verified=True)
    lines2 = process_subject_payments("2026-02", {"S1": subj}, protocol, fy_totals)
    assert lines2[0].fy_cumulative == 4000.0
    assert lines2[0].fy_threshold_flagged is True


def test_br11_sdv_roll_forward_paid_in_next_cycle(protocol, sites):
    subj = make_subject("S1", consent_date=date(2026, 2, 1))
    engine = TrialEngine(protocol=protocol, sites=sites, subjects={"S1": subj})
    engine.run(
        [
            {"event_type": "SCREEN", "event_date": "2026-02-02", "subject_id": "S1"},
            {"event_type": "RANDOMISE", "event_date": "2026-02-05", "subject_id": "S1"},
            {"event_type": "VISIT", "event_date": "2026-02-12", "subject_id": "S1", "visit_code": "V1_D7", "sdv_verified": False},
            {"event_type": "PAYMENT_CYCLE", "event_date": "2026-02-28", "cycle": "2026-02"},
            {"event_type": "SDV_VERIFY", "event_date": "2026-03-03", "subject_id": "S1", "visit_code": "V1_D7"},
            {"event_type": "PAYMENT_CYCLE", "event_date": "2026-03-31", "cycle": "2026-03"},
        ]
    )
    feb_s01 = next(s for s in engine.site_statements if s.cycle == "2026-02" and s.site_id == "S01")
    mar_s01 = next(s for s in engine.site_statements if s.cycle == "2026-03" and s.site_id == "S01")
    assert "S1:V1_D7" in feb_s01.rolled_forward_visit_keys
    assert "S1:V1_D7" in mar_s01.paid_visit_keys
    assert len(engine.subject_payments) == 1
    assert engine.subject_payments[0].cycle == "2026-03"


def test_br09_screen_failure_payment_limit_per_site(protocol, sites):
    protocol.site_screen_failure_limit_per_site = 1
    s1 = make_subject("SF1", labs={"hb": 8.0, "alt": 25.0, "creatinine": 0.9})
    s2 = make_subject("SF2", labs={"hb": 8.5, "alt": 25.0, "creatinine": 0.9})
    screen_subject(s1, sites["S01"], sites, protocol, date(2026, 2, 2))
    screen_subject(s2, sites["S01"], sites, protocol, date(2026, 2, 3))

    stmts = process_site_payments("2026-02", sites, {"SF1": s1, "SF2": s2}, [], protocol, set())
    s01 = next(s for s in stmts if s.site_id == "S01")
    # Only 1 screen failure paid despite 2 screen failures
    assert s01.screening_fees == protocol.site_screening_fee


def test_br12_engine_end_to_end_precedence(protocol, sites):
    subj = make_subject("S1", consent_date=date(2026, 2, 1))
    engine = TrialEngine(protocol=protocol, sites=sites, subjects={"S1": subj})
    events = [
        {"event_type": "RANDOMISE", "event_date": "2026-02-05", "subject_id": "S1"},  # Blocked: not screened
        {"event_type": "SCREEN", "event_date": "2026-02-02", "subject_id": "S1"},
        {"event_type": "RANDOMISE", "event_date": "2026-02-05", "subject_id": "S1"},
        {"event_type": "VISIT", "event_date": "2026-02-12", "subject_id": "S1", "visit_code": "V1_D7", "sdv_verified": True},
        {"event_type": "PAYMENT_CYCLE", "event_date": "2026-02-28", "cycle": "2026-02"},
    ]
    engine.run(events, strict=False)
    assert len(engine.rejected_events) == 1
    assert subj.visits[0].status == VisitStatus.IN_WINDOW
    assert len(engine.subject_payments) == 1
