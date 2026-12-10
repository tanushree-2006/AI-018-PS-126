"""Tests for BR-01 (Screening), BR-02 (Site/Trial Caps & IRB), BR-03 (Randomisation), and Loaders."""

from datetime import date
import pytest

from src.loaders import load_protocol
from src.models import RuleViolationError, SiteStatus, SubjectStatus, ValidationError
from src.randomisation import RandomisationAllocator, compute_stratum
from src.screening import screen_subject
from tests.conftest import make_subject


def test_br01_screening_inclusive_boundaries(protocol, sites):
    s_low = make_subject("S1", age=18, bmi=18.5)
    s_high = make_subject("S2", age=65, bmi=35.0)
    assert screen_subject(s_low, sites["S01"], sites, protocol, date(2026, 2, 2)).passed is True
    assert screen_subject(s_high, sites["S01"], sites, protocol, date(2026, 2, 2)).passed is True


def test_br01_screening_failures_and_rescreen_rules(protocol, sites):
    # Lab failure only -> eligible for 1 re-screen after 30 days
    subj = make_subject("S1", labs={"hb": 9.0, "alt": 25.0, "creatinine": 0.9})
    res1 = screen_subject(subj, sites["S01"], sites, protocol, date(2026, 2, 2))
    assert res1.passed is False
    assert res1.lab_failure_only is True
    assert subj.status == SubjectStatus.SCREEN_FAILED

    # Too early (< 30 days)
    with pytest.raises(RuleViolationError, match="wait 30 days"):
        screen_subject(subj, sites["S01"], sites, protocol, date(2026, 2, 20), updated_labs={"hb": 12.5})

    # Valid re-screen on day 30
    res2 = screen_subject(
        subj, sites["S01"], sites, protocol, date(2026, 3, 4), updated_labs={"hb": 12.5}
    )
    assert res2.passed is True
    assert subj.status == SubjectStatus.ELIGIBLE

    # Other-trial within 90 days -> non-lab failure, cannot re-screen
    subj2 = make_subject("S2", last_other_trial_date=date(2026, 1, 1))
    res_other = screen_subject(subj2, sites["S01"], sites, protocol, date(2026, 2, 10))
    assert res_other.passed is False
    assert res_other.lab_failure_only is False
    with pytest.raises(RuleViolationError, match="not lab-only"):
        screen_subject(subj2, sites["S01"], sites, protocol, date(2026, 4, 1))


def test_br02_irb_expiry_places_site_on_hold_and_blocks_enrolment(protocol, sites):
    sites["S01"].irb_expiry_date = date(2026, 2, 1)
    subj = make_subject("S1")
    with pytest.raises(RuleViolationError, match="ON_HOLD"):
        screen_subject(subj, sites["S01"], sites, protocol, date(2026, 2, 2))
    assert sites["S01"].status == SiteStatus.ON_HOLD


def test_br02_site_and_trial_caps(protocol, sites):
    protocol.trial_cap = 2
    sites["S01"].enrolment_cap = 2
    allocator = RandomisationAllocator(protocol)

    for i in range(1, 3):
        subj = make_subject(f"S{i}", consent_date=date(2026, 2, 1))
        screen_subject(subj, sites["S01"], sites, protocol, date(2026, 2, 2))
        allocator.randomise_subject(subj, sites["S01"], sites, date(2026, 2, 3))

    # Site cap reached
    subj3 = make_subject("S3", site_id="S01")
    with pytest.raises(RuleViolationError, match="enrolment cap"):
        screen_subject(subj3, sites["S01"], sites, protocol, date(2026, 2, 4))

    # Trial cap reached even at another site
    subj4 = make_subject("S4", site_id="S02")
    with pytest.raises(RuleViolationError, match="overall enrolment cap"):
        screen_subject(subj4, sites["S02"], sites, protocol, date(2026, 2, 4))


def test_br03_stratum_block_randomisation_and_14_day_consent(protocol, sites):
    assert compute_stratum("F", 44) == "F_LT45"
    assert compute_stratum("M", 45) == "M_GE45"

    allocator = RandomisationAllocator(protocol)
    s1 = make_subject("S1", sex="F", age=30, consent_date=date(2026, 2, 1))
    screen_subject(s1, sites["S01"], sites, protocol, date(2026, 2, 2))
    arm1 = allocator.randomise_subject(s1, sites["S01"], sites, date(2026, 2, 15))  # 14 days exact
    assert arm1 == protocol.allocation_sequences["F_LT45"][0]
    assert s1.subject_number == "S01-001"

    # 15 days -> consent expired
    s2 = make_subject("S2", sex="F", age=30, consent_date=date(2026, 2, 1))
    screen_subject(s2, sites["S01"], sites, protocol, date(2026, 2, 2))
    with pytest.raises(RuleViolationError, match="consent expired"):
        allocator.randomise_subject(s2, sites["S01"], sites, date(2026, 2, 16))
    assert s2.status == SubjectStatus.CONSENT_EXPIRED
    assert sites["S01"].enrolled_count == 1  # Expired consent does not consume a slot


def test_loader_missing_file_raises_validation_error():
    with pytest.raises(ValidationError):
        load_protocol("nonexistent_protocol.json")


def test_br01_age_bmi_exclusion_and_second_rescreen_blocked(protocol, sites):
    # Age < 18, BMI > 35, excluded condition all recorded together
    s_bad = make_subject("S_BAD", age=17, bmi=35.1, conditions=["pregnancy"])
    res = screen_subject(s_bad, sites["S01"], sites, protocol, date(2026, 2, 2))
    assert res.passed is False
    assert len(res.failure_reasons) == 3

    # Max 1 re-screen enforced even for lab-only failures
    s_lab = make_subject("S_LAB", labs={"hb": 9.0, "alt": 25.0, "creatinine": 0.9})
    screen_subject(s_lab, sites["S01"], sites, protocol, date(2026, 2, 1))
    res2 = screen_subject(
        s_lab, sites["S01"], sites, protocol, date(2026, 3, 5), updated_labs={"hb": 9.2}
    )
    assert res2.passed is False
    with pytest.raises(RuleViolationError, match="maximum re-screens"):
        screen_subject(
            s_lab, sites["S01"], sites, protocol, date(2026, 4, 10), updated_labs={"hb": 13.0}
        )


def test_br03_reconsent_and_stratum_exhaustion(protocol, sites):
    allocator = RandomisationAllocator(protocol)
    s1 = make_subject("S1", sex="F", age=30, consent_date=date(2026, 2, 1))
    screen_subject(s1, sites["S01"], sites, protocol, date(2026, 2, 2))

    # Re-consent rescues expired consent
    arm = allocator.randomise_subject(
        s1, sites["S01"], sites, date(2026, 2, 20), new_consent_date=date(2026, 2, 18)
    )
    assert arm == protocol.allocation_sequences["F_LT45"][0]

    # Exhaust stratum sequence
    protocol.allocation_sequences["M_GE45"] = ["A"]
    allocator2 = RandomisationAllocator(protocol)
    m1 = make_subject("M1", sex="M", age=50, consent_date=date(2026, 2, 1))
    m2 = make_subject("M2", sex="M", age=52, consent_date=date(2026, 2, 1))
    screen_subject(m1, sites["S01"], sites, protocol, date(2026, 2, 2))
    screen_subject(m2, sites["S02"], sites, protocol, date(2026, 2, 2))
    allocator2.randomise_subject(m1, sites["S01"], sites, date(2026, 2, 3))
    with pytest.raises(RuleViolationError, match="exhausted"):
        allocator2.randomise_subject(m2, sites["S02"], sites, date(2026, 2, 3))
