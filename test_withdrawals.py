from datetime import date

from src.models import Subject
from src.withdrawals import withdraw_participant


def test_participant_withdrawal():
    subject = Subject("SUB-X", "SITE-A", 30, "F", 165, 60, 22,
                      date(2026, 1, 1), date(2025, 12, 30), "PASS",
                      13.5, 100, "none", 120)
    result = withdraw_participant(subject, date(2026, 2, 1))
    assert subject.withdrawn is True
    assert result["early_termination_due"] == date(2026, 2, 15)
    assert result["slot_freed"] is False
