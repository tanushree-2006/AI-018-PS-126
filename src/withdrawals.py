"""Subject withdrawal and early-termination visit scheduling (BR-07)."""

from __future__ import annotations

from datetime import date, timedelta

from .models import (
    Protocol,
    RuleViolationError,
    Subject,
    SubjectStatus,
    Visit,
    VisitStatus,
    Withdrawal,
)


def withdraw_subject(
    subject: Subject,
    withdrawal_date: date,
    reason: str,
    protocol: Protocol,
) -> Withdrawal:
    """Withdraw a subject, retain prior data, freeze future visits, and schedule ET visit (BR-07)."""
    if subject.status in (SubjectStatus.SCREEN_FAILED, SubjectStatus.CONSENT_EXPIRED):
        raise RuleViolationError(
            f"Cannot withdraw subject '{subject.subject_id}' in status {subject.status.value}"
        )
    if subject.status == SubjectStatus.WITHDRAWN:
        raise RuleViolationError(f"Subject '{subject.subject_id}' is already withdrawn")

    next_reimbursement = 0.0
    next_site_fee = 0.0
    for visit in subject.visits:
        if visit.status == VisitStatus.SCHEDULED:
            if next_reimbursement == 0.0:
                next_reimbursement = visit.subject_reimbursement
                next_site_fee = visit.site_fee
            visit.status = VisitStatus.CANCELLED

    et_due = withdrawal_date + timedelta(days=protocol.et_window_days)
    subject.withdrawal_date = withdrawal_date
    subject.withdrawal_reason = reason
    subject.status = SubjectStatus.WITHDRAWN

    if subject.randomisation_date is not None:
        subject.visits.append(
            Visit(
                visit_code="ET",
                subject_id=subject.subject_id,
                site_id=subject.site_id,
                day_offset=(withdrawal_date - subject.randomisation_date).days,
                target_date=withdrawal_date,
                window_start=withdrawal_date,
                window_end=et_due,
                subject_reimbursement=next_reimbursement,
                site_fee=next_site_fee,
                is_eos=False,
                status=VisitStatus.SCHEDULED,
            )
        )

    return Withdrawal(
        subject_id=subject.subject_id,
        site_id=subject.site_id,
        withdrawal_date=withdrawal_date,
        reason=reason,
        et_visit_due_date=et_due,
    )
