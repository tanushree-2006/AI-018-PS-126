"""Shared pytest fixtures for PS-126 clinical trial tests."""

from datetime import date
from pathlib import Path
import pytest

from src.loaders import load_protocol
from src.models import Protocol, Site, SiteStatus, Subject


DATA_DIR = Path(__file__).resolve().parent.parent / "data"


@pytest.fixture
def protocol() -> Protocol:
    return load_protocol(DATA_DIR / "protocol.json")


@pytest.fixture
def sites() -> dict[str, Site]:
    return {
        "S01": Site(
            site_id="S01",
            name="Site One",
            enrolment_cap=3,
            activation_date=date(2026, 1, 1),
            irb_expiry_date=date(2027, 1, 1),
            status=SiteStatus.ACTIVE,
        ),
        "S02": Site(
            site_id="S02",
            name="Site Two",
            enrolment_cap=3,
            activation_date=date(2026, 1, 1),
            irb_expiry_date=date(2027, 1, 1),
            status=SiteStatus.ACTIVE,
        ),
    }


def make_subject(
    subject_id: str = "SUBJ-1",
    site_id: str = "S01",
    sex: str = "F",
    age: int = 30,
    bmi: float = 24.0,
    consent_date: date = date(2026, 2, 1),
    distance_km: float = 20.0,
    labs: dict[str, float] | None = None,
    conditions: list[str] | None = None,
    last_other_trial_date: date | None = None,
) -> Subject:
    return Subject(
        subject_id=subject_id,
        site_id=site_id,
        sex=sex,
        age=age,
        bmi=bmi,
        consent_date=consent_date,
        distance_km=distance_km,
        lab_values=labs or {"hb": 13.0, "alt": 25.0, "creatinine": 0.9},
        conditions=conditions or [],
        last_other_trial_date=last_other_trial_date,
    )
