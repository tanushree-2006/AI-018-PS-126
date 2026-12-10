"""Unit tests for CSV report generation and exports."""

from pathlib import Path

from src.loaders import load_events, load_protocol, load_sites, load_subjects
from src.main import TrialEngine
from src.reports import export_all_reports

DATA_DIR = Path(__file__).resolve().parent.parent / "data"


def test_export_all_reports_creates_csv_files(tmp_path: Path):
    engine = TrialEngine(
        protocol=load_protocol(DATA_DIR / "protocol.json"),
        sites=load_sites(DATA_DIR / "sites.csv"),
        subjects=load_subjects(DATA_DIR / "subjects.csv"),
    )
    engine.run(load_events(DATA_DIR / "events.json"))
    export_all_reports(
        tmp_path,
        engine.sites,
        engine.subjects,
        engine.subject_payments,
        engine.site_statements,
        rejected_events=engine.rejected_events,
    )

    for fname in (
        "enrolment_dashboard.csv",
        "visit_calendar.csv",
        "deviation_log.csv",
        "subject_payments.csv",
        "site_payments.csv",
        "rejected_events.csv",
    ):
        assert (tmp_path / fname).exists()
