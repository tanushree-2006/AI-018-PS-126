from datetime import date

from src.loaders import load_randomisation_sequences
from src.models import Subject
from src.randomisation import (consent_is_current, randomise_subject, stratum_key)


def subject(sex="F", age=30):
    return Subject("SUB-X", "SITE-A", age, sex, 165, 60, 22,
                   date(2026, 1, 1), date(2025, 12, 30), "PASS",
                   13.5, 100, "none", 120)


def test_stratum_key():
    assert stratum_key(subject("F", 44)) == "F-UNDER-45"
    assert stratum_key(subject("M", 45)) == "M-45-PLUS"


def test_consent_expired():
    assert consent_is_current(date(2026, 1, 1), date(2026, 1, 15)) is True
    assert consent_is_current(date(2026, 1, 1), date(2026, 1, 16)) is False


def test_randomisation_allocation():
    sequences = load_randomisation_sequences("data")
    participant = subject()
    result, status = randomise_subject(
        participant, sequences, {}, date(2026, 1, 10), 0, {})
    assert result in ("A", "B")
    assert status == "RANDOMISED"
    assert participant.participant_id == "SITE-A-001"


def test_fresh_consent_required():
    participant = subject()
    result, status = randomise_subject(
        participant, load_randomisation_sequences("data"), {},
        date(2026, 2, 1), 0, {})
    assert result is None
    assert status == "FRESH_CONSENT_REQUIRED"
