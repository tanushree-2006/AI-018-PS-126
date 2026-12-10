"""Unit tests for stratified block randomisation and sequential numbering (BR-03)."""

from datetime import date

from src.randomisation import RandomisationAllocator, compute_stratum
from src.screening import screen_subject
from tests.conftest import make_subject


def test_sequential_subject_numbers_per_site(protocol, sites):
    allocator = RandomisationAllocator(protocol)
    s1 = make_subject("S1", site_id="S01", sex="F", age=30, consent_date=date(2026, 2, 1))
    s2 = make_subject("S2", site_id="S01", sex="F", age=32, consent_date=date(2026, 2, 1))
    s3 = make_subject("S3", site_id="S02", sex="M", age=50, consent_date=date(2026, 2, 1))

    for subj in (s1, s2, s3):
        screen_subject(subj, sites[subj.site_id], sites, protocol, date(2026, 2, 2))
        allocator.randomise_subject(subj, sites[subj.site_id], sites, date(2026, 2, 3))

    assert s1.subject_number == "S01-001"
    assert s2.subject_number == "S01-002"
    assert s3.subject_number == "S02-001"
    assert compute_stratum("M", 50) == "M_GE45"
