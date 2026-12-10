"""Unit tests for withdrawal edge cases (BR-07)."""

from datetime import date

from src.models import SubjectStatus
from src.randomisation import RandomisationAllocator
from src.screening import screen_subject
from src.visits import generate_visit_schedule, record_visit
from src.withdrawals import withdraw_subject
from tests.conftest import make_subject


def test_withdrawal_after_all_visits_completed_has_zero_et_reimbursement(protocol, sites):
    subj = make_subject("S1", consent_date=date(2026, 2, 1))
    screen_subject(subj, sites["S01"], sites, protocol, date(2026, 2, 2))
    RandomisationAllocator(protocol).randomise_subject(subj, sites["S01"], sites, date(2026, 2, 5))
    generate_visit_schedule(subj, protocol)

    for v in subj.visits:
        record_visit(subj, v.visit_code, v.target_date, protocol, sdv_verified=True)

    wd = withdraw_subject(subj, date(2026, 8, 1), "Late withdrawal", protocol)
    assert subj.status == SubjectStatus.WITHDRAWN
    assert wd.et_visit_due_date == date(2026, 8, 15)
    et_visit = next(v for v in subj.visits if v.visit_code == "ET")
    assert et_visit.subject_reimbursement == 0.0
