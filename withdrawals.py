"""Participant withdrawal and early termination handling."""

from datetime import date, timedelta

from .models import Subject


def withdraw_participant(subject: Subject, withdrawal_date: date) -> dict:
    """Mark a participant withdrawn and schedule early termination within 14 days."""
    subject.withdrawn = True
    subject.randomisation_status = "WITHDRAWN"
    return {
        "withdrawn": True,
        "withdrawal_date": withdrawal_date,
        "early_termination_due": withdrawal_date + timedelta(days=14),
        "slot_freed": False,
    }
