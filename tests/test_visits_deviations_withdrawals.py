"""Tests for BR-04 (Visit Schedule), BR-05 (Classification), BR-06 (Deviations), BR-07 (Withdrawals)."""

from datetime import date
import pytest

from src.deviations import acknowledge_pi_deviations, record_deviation, resolve_site_capa
from src.models import (
    Deviation,
    DeviationSeverity,
    RuleViolationError,
    SiteStatus,
    SubjectStatus,
    VisitStatus,
)
from src.randomisation import RandomisationAllocator
from src.screening import screen_subject
from src.visits import generate_visit_schedule, mark_missed_visits, record_visit
from src.withdrawals import withdraw_subject
from tests.conftest import make_subject


def _enrol_subject(protocol, sites, subject_id="S1", rand_date=date(2026, 2, 10)):
    subj = make_subject(subject_id, consent_date=date(2026, 2, 1))
    screen_subject(subj, sites["S01"], sites, protocol, date(2026, 2, 2))
    RandomisationAllocator(protocol).randomise_subject(subj, sites["S01"], sites, rand_date)
    generate_visit_schedule(subj, protocol)
    return subj


def test_br04_visit_schedule_day0_and_eos_asymmetric_window(protocol, sites):
    subj = _enrol_subject(protocol, sites, rand_date=date(2026, 2, 10))
    assert len(subj.visits) == 6
    v1 = subj.visits[0]
    assert v1.visit_code == "V1_D7"
    assert v1.target_date == date(2026, 2, 17)
    assert v1.window_start == date(2026, 2, 15)
    assert v1.window_end == date(2026, 2, 19)

    eos = subj.visits[-1]
    assert eos.visit_code == "V6_EOS"
    assert eos.target_date == date(2026, 7, 28)
    assert eos.window_start == date(2026, 7, 14)  # -14 days
    assert eos.window_end == date(2026, 8, 18)  # +21 days


def test_br05_visit_classification_order_guard_and_ltfu(protocol, sites):
    subj = _enrol_subject(protocol, sites, rand_date=date(2026, 2, 10))

    # Cannot record V2 before V1 window opens (2026-02-15)
    with pytest.raises(RuleViolationError, match="before previous visit"):
        record_visit(subj, "V2_D14", date(2026, 2, 14), protocol)

    # Mark V1 and V2 missed after V2 grace period (V2 window_end=2026-02-26 + 7 = 2026-03-05)
    missed = mark_missed_visits(subj, date(2026, 3, 6), protocol)
    assert len(missed) == 2
    assert subj.status == SubjectStatus.LOST_TO_FOLLOW_UP


def test_br06_deviations_pi_ack_and_site_audit_capa(protocol, sites):
    subj = _enrol_subject(protocol, sites, rand_date=date(2026, 2, 10))
    record_visit(subj, "V1_D7", date(2026, 2, 17), protocol, sdv_verified=True)
    record_visit(subj, "V2_D14", date(2026, 2, 24), protocol, sdv_verified=True)

    all_subjects = {subj.subject_id: subj}
    # 1 major deviation out of 2 completed visits = 50% (>10%) -> FOR_AUDIT
    # 2 major deviations (>1) -> PI ack required within 10 days
    record_deviation(
        subj,
        sites["S01"],
        all_subjects,
        Deviation("D1", subj.subject_id, "S01", date(2026, 2, 18), DeviationSeverity.MAJOR, "Lab delay", "V1_D7"),
        protocol,
    )
    assert sites["S01"].status == SiteStatus.FOR_AUDIT
    assert sites["S01"].capa_required is True
    assert subj.pi_ack_required is False

    record_deviation(
        subj,
        sites["S01"],
        all_subjects,
        Deviation("D2", subj.subject_id, "S01", date(2026, 2, 25), DeviationSeverity.MAJOR, "Dosing error", "V2_D14"),
        protocol,
    )
    assert subj.pi_ack_required is True
    assert subj.pi_ack_due_date == date(2026, 3, 7)
    assert acknowledge_pi_deviations(subj, date(2026, 3, 5)) is True

    resolve_site_capa(sites["S01"], date(2026, 3, 6))
    assert sites["S01"].status == SiteStatus.ACTIVE


def test_br07_withdrawal_retains_slot_and_schedules_et_visit(protocol, sites):
    subj = _enrol_subject(protocol, sites, rand_date=date(2026, 2, 10))
    record_visit(subj, "V1_D7", date(2026, 2, 17), protocol, sdv_verified=True)

    wd = withdraw_subject(subj, date(2026, 2, 20), "Adverse event", protocol)
    assert subj.status == SubjectStatus.WITHDRAWN
    assert sites["S01"].enrolled_count == 1  # Slot NOT freed
    assert wd.et_visit_due_date == date(2026, 3, 6)

    et_visit = next(v for v in subj.visits if v.visit_code == "ET")
    assert et_visit.subject_reimbursement == 1500.0  # Next scheduled visit (V2_D14)
    record_visit(subj, "ET", date(2026, 2, 25), protocol, sdv_verified=True)
    assert et_visit.status == VisitStatus.EARLY_TERMINATION


def test_br02_br05_non_consecutive_missed_visits_and_irb_followup_allowed(protocol, sites):
    subj = _enrol_subject(protocol, sites, rand_date=date(2026, 2, 10))

    # V1 missed (grace ends 2026-02-19 + 7 = 2026-02-26)
    mark_missed_visits(subj, date(2026, 2, 27), protocol)
    assert subj.visits[0].status == VisitStatus.MISSED
    assert subj.status == SubjectStatus.RANDOMISED  # Only 1 missed so far

    # Even if site IRB expires now, follow-up visit for randomised subject still works
    sites["S01"].irb_expiry_date = date(2026, 2, 20)
    sites["S01"].status = SiteStatus.ON_HOLD
    v2 = record_visit(subj, "V2_D14", date(2026, 2, 24), protocol, sdv_verified=True)
    assert v2.status == VisitStatus.IN_WINDOW

    # V3 missed -> still 1 consecutive miss (V2 reset streak)
    mark_missed_visits(subj, date(2026, 3, 25), protocol)
    assert subj.visits[2].status == VisitStatus.MISSED
    assert subj.status == SubjectStatus.RANDOMISED


def test_br06_four_minor_deviations_trigger_overdue_pi_ack(protocol, sites):
    subj = _enrol_subject(protocol, sites, rand_date=date(2026, 2, 10))
    all_subjects = {subj.subject_id: subj}
    for i in range(1, 5):
        record_deviation(
            subj,
            sites["S01"],
            all_subjects,
            Deviation(f"M{i}", subj.subject_id, "S01", date(2026, 2, 10 + i), DeviationSeverity.MINOR, "Minor"),
            protocol,
        )
    assert subj.pi_ack_required is True
    assert subj.pi_ack_due_date == date(2026, 2, 24)
    # Acknowledging on 2026-02-26 is overdue -> returns False
    assert acknowledge_pi_deviations(subj, date(2026, 2, 26)) is False
