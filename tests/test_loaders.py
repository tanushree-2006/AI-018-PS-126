"""Unit tests for JSON and CSV loaders and schema validation."""

from pathlib import Path
import pytest

from src.loaders import load_events, load_protocol, load_sites, load_subjects
from src.models import ValidationError

DATA_DIR = Path(__file__).resolve().parent.parent / "data"


def test_load_sample_data_files():
    protocol = load_protocol(DATA_DIR / "protocol.json")
    sites = load_sites(DATA_DIR / "sites.csv")
    subjects = load_subjects(DATA_DIR / "subjects.csv")
    events = load_events(DATA_DIR / "events.json")

    assert protocol.protocol_id == "PS-126-DEMO"
    assert "S01" in sites
    assert "SUBJ-001" in subjects
    assert len(events) > 0


def test_invalid_paths_raise_validation_error():
    with pytest.raises(ValidationError):
        load_sites("missing_sites.csv")
    with pytest.raises(ValidationError):
        load_subjects("missing_subjects.csv")
    with pytest.raises(ValidationError):
        load_events("missing_events.json")
