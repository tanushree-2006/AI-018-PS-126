"""Unit tests for the local HTML dashboard renderer."""

from pathlib import Path

from src.dashboard import render_dashboard_html
from src.loaders import load_events, load_protocol, load_sites, load_subjects
from src.main import TrialEngine

DATA_DIR = Path(__file__).resolve().parent.parent / "data"


def test_render_dashboard_html_contains_sections():
    engine = TrialEngine(
        protocol=load_protocol(DATA_DIR / "protocol.json"),
        sites=load_sites(DATA_DIR / "sites.csv"),
        subjects=load_subjects(DATA_DIR / "subjects.csv"),
    )
    engine.run(load_events(DATA_DIR / "events.json"))
    html_out = render_dashboard_html(engine)

    assert "PS-126-DEMO" in html_out
    assert "Enrolment Dashboard" in html_out
    assert "Site Payment Statements" in html_out
    assert "Subject Reimbursements" in html_out
    assert "Visit Calendar" in html_out
