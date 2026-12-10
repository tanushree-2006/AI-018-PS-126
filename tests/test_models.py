from datetime import date

from src.models import Site, Subject, Visit


def make_subject():
    return Subject("SUB-X", "SITE-A", 30, "F", 165, 60, 22.0,
                   date(2026, 1, 1), date(2025, 12, 30), "PASS",
                   13.5, 100, "none", 120)


def test_site_object():
    """A Site is created from one site record."""
    site = Site("SITE-A", "Demo", date(2027, 1, 1), 40)
    assert site.status == "ACTIVE"


def test_subject_object():
    """A Subject stores age and BMI correctly."""
    subject = make_subject()
    assert subject.age == 30
    assert subject.bmi == 22.0


def test_visit_object_defaults():
    """An empty actual visit date is represented by None."""
    visit = Visit("SUB-X", "Day 7", date(2026, 1, 8), None, "MISSED", False)
    assert visit.actual_date is None
