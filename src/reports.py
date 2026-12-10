"""Enrolment dashboards, visit calendars, deviation logs, and payment reports."""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Dict, List

from .models import (
    Site,
    SitePaymentStatement,
    Subject,
    SubjectPaymentLine,
)


def generate_enrolment_dashboard(sites: Dict[str, Site], subjects: Dict[str, Subject]) -> List[Dict]:
    """Build per-site enrolment summary rows."""
    rows: List[Dict] = []
    for site in sites.values():
        site_subjects = [s for s in subjects.values() if s.site_id == site.site_id]
        status_counts: Dict[str, int] = {}
        for subj in site_subjects:
            status_counts[subj.status.value] = status_counts.get(subj.status.value, 0) + 1
        rows.append(
            {
                "site_id": site.site_id,
                "site_name": site.name,
                "site_status": site.status.value,
                "enrolled_count": site.enrolled_count,
                "enrolment_cap": site.enrolment_cap,
                "screen_failed": status_counts.get("SCREEN_FAILED", 0),
                "withdrawn": status_counts.get("WITHDRAWN", 0),
                "lost_to_follow_up": status_counts.get("LOST_TO_FOLLOW_UP", 0),
                "completed": status_counts.get("COMPLETED", 0),
                "payment_withheld": site.payment_withheld,
            }
        )
    return rows


def generate_visit_calendar(subjects: Dict[str, Subject]) -> List[Dict]:
    """Build flattened visit calendar rows across all randomised/withdrawn subjects."""
    rows: List[Dict] = []
    for subj in subjects.values():
        for v in subj.visits:
            rows.append(
                {
                    "subject_id": subj.subject_id,
                    "subject_number": subj.subject_number or "",
                    "site_id": subj.site_id,
                    "visit_code": v.visit_code,
                    "target_date": v.target_date.isoformat(),
                    "window_start": v.window_start.isoformat(),
                    "window_end": v.window_end.isoformat(),
                    "actual_date": v.actual_date.isoformat() if v.actual_date else "",
                    "status": v.status.value,
                    "sdv_verified": v.sdv_verified,
                }
            )
    return rows


def generate_deviation_log(subjects: Dict[str, Subject]) -> List[Dict]:
    """Build protocol deviation log with PI acknowledgement status."""
    rows: List[Dict] = []
    for subj in subjects.values():
        for dev in subj.deviations:
            rows.append(
                {
                    "deviation_id": dev.deviation_id,
                    "subject_id": dev.subject_id,
                    "site_id": dev.site_id,
                    "deviation_date": dev.deviation_date.isoformat(),
                    "severity": dev.severity.value,
                    "visit_code": dev.visit_code or "",
                    "description": dev.description,
                    "pi_ack_required": subj.pi_ack_required,
                    "pi_ack_due_date": subj.pi_ack_due_date.isoformat()
                    if subj.pi_ack_due_date
                    else "",
                    "pi_acknowledged": subj.pi_acknowledged,
                }
            )
    return rows


def export_csv(rows: List[Dict], output_path: str | Path) -> None:
    """Write a list of flat dictionaries to CSV."""
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def export_all_reports(
    output_dir: str | Path,
    sites: Dict[str, Site],
    subjects: Dict[str, Subject],
    subject_payments: List[SubjectPaymentLine],
    site_statements: List[SitePaymentStatement],
    rejected_events: List[Dict[str, str]] | None = None,
) -> None:
    """Export enrolment, visit calendar, deviation log, payment, and audit CSV reports."""
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)

    export_csv(generate_enrolment_dashboard(sites, subjects), out / "enrolment_dashboard.csv")
    export_csv(generate_visit_calendar(subjects), out / "visit_calendar.csv")
    export_csv(generate_deviation_log(subjects), out / "deviation_log.csv")
    if rejected_events is not None:
        export_csv(rejected_events, out / "rejected_events.csv")
    export_csv(
        [
            {
                "cycle": p.cycle,
                "subject_id": p.subject_id,
                "site_id": p.site_id,
                "visit_code": p.visit_code,
                "visit_date": p.visit_date.isoformat(),
                "visit_amount": p.visit_amount,
                "travel_amount": p.travel_amount,
                "total_amount": p.total_amount,
                "fy_cumulative": p.fy_cumulative,
                "fy_threshold_flagged": p.fy_threshold_flagged,
            }
            for p in subject_payments
        ],
        out / "subject_payments.csv",
    )
    export_csv(
        [
            {
                "cycle": s.cycle,
                "site_id": s.site_id,
                "gross_visit_fees": s.gross_visit_fees,
                "screening_fees": s.screening_fees,
                "gross_total": s.gross_total,
                "holdback_amount": s.holdback_amount,
                "query_deductions": s.query_deductions,
                "net_before_tds": s.net_before_tds,
                "tds_amount": s.tds_amount,
                "net_payable": s.net_payable,
                "withheld": s.withheld,
                "withhold_reason": s.withhold_reason or "",
                "paid_visits": ";".join(s.paid_visit_keys),
                "rolled_forward_visits": ";".join(s.rolled_forward_visit_keys),
            }
            for s in site_statements
        ],
        out / "site_payments.csv",
    )
