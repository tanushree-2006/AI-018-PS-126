"""Protocol deviation tracking, PI acknowledgement, and site audit/CAPA rules (BR-06)."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Dict

from .models import (
    Deviation,
    DeviationSeverity,
    Protocol,
    RuleViolationError,
    Site,
    SiteStatus,
    Subject,
    VisitStatus,
)


def record_deviation(
    subject: Subject,
    site: Site,
    all_subjects: Dict[str, Subject],
    deviation: Deviation,
    protocol: Protocol,
) -> None:
    """Record a deviation and enforce PI acknowledgement and site audit/CAPA thresholds (BR-06)."""
    subject.deviations.append(deviation)

    if deviation.visit_code and deviation.severity == DeviationSeverity.MAJOR:
        for visit in subject.visits:
            if visit.visit_code == deviation.visit_code:
                visit.has_major_deviation = True
                break

    minor_count = sum(1 for d in subject.deviations if d.severity == DeviationSeverity.MINOR)
    major_count = sum(1 for d in subject.deviations if d.severity == DeviationSeverity.MAJOR)
    if (minor_count > 3 or major_count > 1) and not subject.pi_ack_required:
        subject.pi_ack_required = True
        subject.pi_ack_due_date = deviation.deviation_date + timedelta(days=10)

    site_subjects = [s for s in all_subjects.values() if s.site_id == site.site_id]
    completed_visits = [
        v
        for s in site_subjects
        for v in s.visits
        if v.status in (VisitStatus.IN_WINDOW, VisitStatus.OUT_OF_WINDOW, VisitStatus.EARLY_TERMINATION)
    ]
    if completed_visits:
        major_dev_visits = sum(1 for v in completed_visits if v.has_major_deviation)
        if (major_dev_visits / len(completed_visits)) > 0.10:
            site.status = SiteStatus.FOR_AUDIT
            site.capa_required = True
            site.audit_reason = (
                f"Major deviation visits {major_dev_visits}/{len(completed_visits)} (>10%)"
            )


def acknowledge_pi_deviations(subject: Subject, ack_date: date) -> bool:
    """Mark PI acknowledgement as complete; returns True if within the 10-day deadline."""
    if not subject.pi_ack_required:
        return True
    subject.pi_acknowledged = True
    for dev in subject.deviations:
        if dev.pi_acknowledged_date is None:
            dev.pi_acknowledged_date = ack_date
    if subject.pi_ack_due_date is None:
        return True
    return ack_date <= subject.pi_ack_due_date


def resolve_site_capa(site: Site, as_of: date) -> None:
    """Resolve site CAPA and restore ACTIVE status if IRB is still valid."""
    if site.status != SiteStatus.FOR_AUDIT:
        raise RuleViolationError(f"Site '{site.site_id}' is not in FOR_AUDIT status")
    site.capa_required = False
    site.audit_reason = None
    if site.irb_expiry_date < as_of:
        site.status = SiteStatus.ON_HOLD
    else:
        site.status = SiteStatus.ACTIVE
