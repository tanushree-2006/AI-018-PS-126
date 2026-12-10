"""Visit schedule generation, classification, and missed-visit tracking (BR-04, BR-05)."""

from __future__ import annotations

from datetime import date, timedelta
from typing import List

from .models import (
    Protocol,
    RuleViolationError,
    Subject,
    SubjectStatus,
    Visit,
    VisitStatus,
)


def generate_visit_schedule(subject: Subject, protocol: Protocol) -> List[Visit]:
    """Generate Day 0-anchored planned visits and allowed windows (BR-04)."""
    if subject.randomisation_date is None:
        raise RuleViolationError(
            f"Cannot generate visit schedule for '{subject.subject_id}': not randomised"
        )

    day_0 = subject.randomisation_date
    visits: List[Visit] = []
    for vdef in protocol.visit_schedule:
        target = day_0 + timedelta(days=vdef.day_offset)
        visits.append(
            Visit(
                visit_code=vdef.visit_code,
                subject_id=subject.subject_id,
                site_id=subject.site_id,
                day_offset=vdef.day_offset,
                target_date=target,
                window_start=target - timedelta(days=vdef.window_minus),
                window_end=target + timedelta(days=vdef.window_plus),
                subject_reimbursement=vdef.subject_reimbursement,
                site_fee=vdef.site_fee,
                is_eos=vdef.is_eos,
            )
        )
    subject.visits = visits
    return visits


def _update_consecutive_missed_status(subject: Subject, protocol: Protocol) -> None:
    """Transition subject to LOST_TO_FOLLOW_UP if consecutive missed visits reach threshold."""
    consecutive = 0
    for visit in subject.visits:
        if visit.visit_code == "ET":
            continue
        if visit.status == VisitStatus.MISSED:
            consecutive += 1
            if consecutive >= protocol.consecutive_missed_ltfu:
                if subject.status == SubjectStatus.RANDOMISED:
                    subject.status = SubjectStatus.LOST_TO_FOLLOW_UP
                return
        elif visit.status in (VisitStatus.IN_WINDOW, VisitStatus.OUT_OF_WINDOW):
            consecutive = 0


def record_visit(
    subject: Subject,
    visit_code: str,
    actual_date: date,
    protocol: Protocol,
    sdv_verified: bool = False,
) -> Visit:
    """Record an attended visit and classify it as IN_WINDOW, OUT_OF_WINDOW, or ET (BR-05)."""
    target_idx = next(
        (i for i, v in enumerate(subject.visits) if v.visit_code == visit_code), None
    )
    if target_idx is None:
        raise RuleViolationError(
            f"Visit '{visit_code}' not found for subject '{subject.subject_id}'"
        )

    visit = subject.visits[target_idx]
    if visit.status != VisitStatus.SCHEDULED:
        raise RuleViolationError(
            f"Visit '{visit_code}' for '{subject.subject_id}' already has status {visit.status.value}"
        )

    if visit_code == "ET":
        if subject.status != SubjectStatus.WITHDRAWN:
            raise RuleViolationError("Early-termination visit requires WITHDRAWN subject status")
        if actual_date < visit.window_start or actual_date > visit.window_end:
            raise RuleViolationError(
                f"ET visit date {actual_date} outside [{visit.window_start}, {visit.window_end}]"
            )
        visit.actual_date = actual_date
        visit.status = VisitStatus.EARLY_TERMINATION
        visit.sdv_verified = sdv_verified
        return visit

    if subject.status != SubjectStatus.RANDOMISED:
        raise RuleViolationError(
            f"Cannot record visit '{visit_code}' for subject '{subject.subject_id}' "
            f"in status {subject.status.value}"
        )

    if target_idx > 0:
        prev_visit = subject.visits[target_idx - 1]
        if actual_date < prev_visit.window_start:
            raise RuleViolationError(
                f"Cannot record '{visit_code}' on {actual_date} before previous visit "
                f"'{prev_visit.visit_code}' window opens ({prev_visit.window_start})"
            )

    missed_cutoff = visit.window_end + timedelta(days=protocol.missed_grace_days)
    if actual_date > missed_cutoff:
        visit.status = VisitStatus.MISSED
        _update_consecutive_missed_status(subject, protocol)
        return visit

    visit.actual_date = actual_date
    visit.sdv_verified = sdv_verified
    if visit.window_start <= actual_date <= visit.window_end:
        visit.status = VisitStatus.IN_WINDOW
    else:
        visit.status = VisitStatus.OUT_OF_WINDOW

    if visit.is_eos:
        subject.status = SubjectStatus.COMPLETED
    return visit


def mark_missed_visits(subject: Subject, as_of: date, protocol: Protocol) -> List[Visit]:
    """Mark overdue scheduled visits as MISSED and check LOST_TO_FOLLOW_UP (BR-05)."""
    newly_missed: List[Visit] = []
    if subject.status != SubjectStatus.RANDOMISED:
        return newly_missed

    for visit in subject.visits:
        if visit.visit_code == "ET" or visit.status != VisitStatus.SCHEDULED:
            continue
        missed_cutoff = visit.window_end + timedelta(days=protocol.missed_grace_days)
        if as_of > missed_cutoff:
            visit.status = VisitStatus.MISSED
            newly_missed.append(visit)

    if newly_missed:
        _update_consecutive_missed_status(subject, protocol)
    return newly_missed
