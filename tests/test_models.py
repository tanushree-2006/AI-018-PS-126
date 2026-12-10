"""Unit tests for domain models and default state enums."""

from datetime import date

from src.models import Query, QueryStatus, Site, SiteStatus, SubjectStatus, Visit, VisitStatus
from tests.conftest import make_subject


def test_site_defaults():
    site = Site("SITE-A", "Demo", 40, date(2026, 1, 1), date(2027, 1, 1))
    assert site.status == SiteStatus.ACTIVE
    assert site.enrolled_count == 0


def test_subject_defaults():
    subject = make_subject("SUB-X", age=30, bmi=22.0)
    assert subject.age == 30
    assert subject.bmi == 22.0
    assert subject.status == SubjectStatus.SCREENING


def test_visit_and_query_defaults():
    visit = Visit(
        visit_code="V1_D7",
        subject_id="SUB-X",
        site_id="SITE-A",
        day_offset=7,
        target_date=date(2026, 1, 8),
        window_start=date(2026, 1, 6),
        window_end=date(2026, 1, 10),
        subject_reimbursement=1500.0,
        site_fee=4000.0,
    )
    assert visit.actual_date is None
    assert visit.status == VisitStatus.SCHEDULED

    query = Query("Q-1", "SITE-A", "SUB-X", date(2026, 1, 1))
    assert query.status == QueryStatus.OPEN
