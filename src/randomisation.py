"""Stratified block randomisation and consent timing validation (BR-02, BR-03)."""

from __future__ import annotations

from datetime import date
from typing import Dict

from .models import (
    Protocol,
    RuleViolationError,
    Site,
    Subject,
    SubjectStatus,
)
from .screening import ensure_site_accepts_enrolment


def compute_stratum(sex: str, age: int) -> str:
    """Return stratum key '<SEX>_<AGE_BAND>' (e.g. 'F_LT45', 'M_GE45') (BR-03)."""
    band = "LT45" if age < 45 else "GE45"
    return f"{sex.upper()}_{band}"


class RandomisationAllocator:
    """Tracks per-stratum cursor positions across the supplied block sequences."""

    def __init__(self, protocol: Protocol) -> None:
        self.protocol = protocol
        self.cursors: Dict[str, int] = {k: 0 for k in protocol.allocation_sequences}

    def randomise_subject(
        self,
        subject: Subject,
        site: Site,
        sites: Dict[str, Site],
        randomisation_date: date,
        new_consent_date: date | None = None,
    ) -> str:
        """Validate caps, eligibility, consent timing, and assign next block arm (BR-02, BR-03)."""
        ensure_site_accepts_enrolment(
            site, self.protocol, sites, randomisation_date, check_caps=True
        )

        if subject.status != SubjectStatus.ELIGIBLE:
            raise RuleViolationError(
                f"Subject '{subject.subject_id}' must be ELIGIBLE to randomise "
                f"(current status: {subject.status.value})"
            )

        if new_consent_date is not None:
            subject.consent_date = new_consent_date

        consent_age_days = (randomisation_date - subject.consent_date).days
        if consent_age_days < 0:
            raise RuleViolationError(
                f"Randomisation date {randomisation_date} precedes consent date {subject.consent_date}"
            )
        if consent_age_days > self.protocol.consent_valid_days:
            subject.status = SubjectStatus.CONSENT_EXPIRED
            raise RuleViolationError(
                f"Subject '{subject.subject_id}' consent expired ({consent_age_days} days > "
                f"{self.protocol.consent_valid_days} days); re-consent required"
            )

        stratum = compute_stratum(subject.sex, subject.age)
        seq = self.protocol.allocation_sequences.get(stratum)
        if not seq:
            raise RuleViolationError(
                f"No allocation sequence configured for stratum '{stratum}'"
            )

        idx = self.cursors.get(stratum, 0)
        if idx >= len(seq):
            raise RuleViolationError(
                f"Allocation sequence exhausted for stratum '{stratum}' (used {idx}/{len(seq)})"
            )

        arm = seq[idx]
        self.cursors[stratum] = idx + 1

        subject.stratum = stratum
        subject.arm = arm
        subject.randomisation_date = randomisation_date
        subject.subject_number = f"{site.site_id}-{site.next_subject_seq:03d}"
        site.next_subject_seq += 1
        site.enrolled_count += 1
        subject.status = SubjectStatus.RANDOMISED
        return arm
