"""Subject screening, re-screening, and site eligibility checks (BR-01, BR-02)."""

from __future__ import annotations

from datetime import date
from typing import Dict, List, Optional

from .models import (
    Protocol,
    RuleViolationError,
    ScreeningRecord,
    Site,
    SiteStatus,
    Subject,
    SubjectStatus,
)


def refresh_site_irb_status(site: Site, as_of: date) -> SiteStatus:
    """Update site to ON_HOLD if IRB has expired as of `as_of` (BR-02)."""
    if site.irb_expiry_date < as_of and site.status == SiteStatus.ACTIVE:
        site.status = SiteStatus.ON_HOLD
    return site.status


def ensure_site_accepts_enrolment(
    site: Site,
    protocol: Protocol,
    sites: Dict[str, Site],
    as_of: date,
    check_caps: bool = True,
) -> None:
    """Validate site activation, IRB expiry, audit hold, and site/trial caps (BR-02)."""
    refresh_site_irb_status(site, as_of)

    if site.activation_date > as_of:
        raise RuleViolationError(
            f"Site '{site.site_id}' is not active yet (activates {site.activation_date})"
        )
    if site.status == SiteStatus.ON_HOLD:
        raise RuleViolationError(
            f"Site '{site.site_id}' is ON_HOLD (IRB expired {site.irb_expiry_date})"
        )
    if site.status == SiteStatus.FOR_AUDIT:
        raise RuleViolationError(
            f"Site '{site.site_id}' is FOR_AUDIT; new screening/randomisation paused until CAPA"
        )
    if site.status != SiteStatus.ACTIVE:
        raise RuleViolationError(
            f"Site '{site.site_id}' status '{site.status.value}' does not allow enrolment"
        )

    if check_caps:
        if site.enrolled_count >= site.enrolment_cap:
            raise RuleViolationError(
                f"Site '{site.site_id}' has reached its enrolment cap ({site.enrolment_cap})"
            )
        total_enrolled = sum(s.enrolled_count for s in sites.values())
        if total_enrolled >= protocol.trial_cap:
            raise RuleViolationError(
                f"Trial has reached overall enrolment cap ({protocol.trial_cap})"
            )


def screen_subject(
    subject: Subject,
    site: Site,
    sites: Dict[str, Site],
    protocol: Protocol,
    screen_date: date,
    updated_labs: Optional[Dict[str, float]] = None,
) -> ScreeningRecord:
    """Evaluate subject eligibility and handle single lab-only re-screening (BR-01, BR-02)."""
    ensure_site_accepts_enrolment(site, protocol, sites, screen_date, check_caps=True)

    if screen_date < subject.consent_date:
        raise RuleViolationError(
            f"Subject '{subject.subject_id}' cannot be screened before consent date "
            f"({subject.consent_date})"
        )

    is_rescreen = len(subject.screenings) > 0
    if is_rescreen:
        last_screen = subject.screenings[-1]
        if last_screen.passed:
            raise RuleViolationError(
                f"Subject '{subject.subject_id}' already passed screening"
            )
        if subject.rescreen_count >= protocol.max_rescreens:
            raise RuleViolationError(
                f"Subject '{subject.subject_id}' exceeded maximum re-screens ({protocol.max_rescreens})"
            )
        if not last_screen.lab_failure_only:
            raise RuleViolationError(
                f"Subject '{subject.subject_id}' is ineligible for re-screen "
                "(previous failure was not lab-only)"
            )
        days_since = (screen_date - last_screen.screen_date).days
        if days_since < protocol.rescreen_wait_days:
            raise RuleViolationError(
                f"Subject '{subject.subject_id}' must wait {protocol.rescreen_wait_days} days "
                f"to re-screen (only {days_since} days elapsed)"
            )
        if updated_labs:
            subject.lab_values.update({k.lower(): v for k, v in updated_labs.items()})
        subject.rescreen_count += 1

    non_lab_failures: List[str] = []
    lab_failures: List[str] = []

    if not (protocol.min_age <= subject.age <= protocol.max_age):
        non_lab_failures.append(
            f"Age {subject.age} outside [{protocol.min_age}, {protocol.max_age}]"
        )
    if not (protocol.min_bmi <= subject.bmi <= protocol.max_bmi):
        non_lab_failures.append(
            f"BMI {subject.bmi} outside [{protocol.min_bmi}, {protocol.max_bmi}]"
        )

    matched_exclusions = [
        c for c in subject.conditions if c.lower() in protocol.excluded_conditions
    ]
    if matched_exclusions:
        non_lab_failures.append(
            f"Exclusion condition(s): {', '.join(sorted(matched_exclusions))}"
        )

    if subject.last_other_trial_date is not None:
        days_since_trial = (screen_date - subject.last_other_trial_date).days
        if days_since_trial <= protocol.other_trial_exclusion_days:
            non_lab_failures.append(
                f"Other-trial participation {days_since_trial} days ago "
                f"(must be > {protocol.other_trial_exclusion_days} days)"
            )

    for lab_name, (low, high) in protocol.lab_ranges.items():
        key = lab_name.lower()
        if key not in subject.lab_values:
            lab_failures.append(f"Missing required lab '{lab_name}'")
        else:
            val = subject.lab_values[key]
            if not (low <= val <= high):
                lab_failures.append(f"Lab '{lab_name}'={val} outside [{low}, {high}]")

    all_failures = non_lab_failures + lab_failures
    passed = len(all_failures) == 0
    lab_failure_only = (len(non_lab_failures) == 0) and (len(lab_failures) > 0)

    record = ScreeningRecord(
        screen_date=screen_date,
        passed=passed,
        failure_reasons=all_failures,
        lab_failure_only=lab_failure_only,
        is_rescreen=is_rescreen,
    )
    subject.screenings.append(record)
    subject.status = SubjectStatus.ELIGIBLE if passed else SubjectStatus.SCREEN_FAILED
    return record
