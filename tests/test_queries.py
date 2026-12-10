"""Unit tests for query counting, overdue deductions, and withholding (BR-10)."""

from datetime import date

from src.models import Query, QueryStatus
from src.queries import count_open_queries, evaluate_site_queries


def test_query_overdue_deduction_idempotent(protocol, sites):
    q = Query("Q-1", "S01", "SUBJ-1", date(2026, 2, 1))
    assert count_open_queries([q], "S01", date(2026, 2, 28)) == 1

    deduction, withheld, _ = evaluate_site_queries("2026-02", sites["S01"], [q], protocol, date(2026, 2, 28))
    assert deduction == 500.0
    assert withheld is False

    # Same overdue query is not deducted twice in next cycle
    deduction2, _, _ = evaluate_site_queries("2026-03", sites["S01"], [q], protocol, date(2026, 3, 31))
    assert deduction2 == 0.0


def test_query_withhold_and_release_hysteresis(protocol, sites):
    queries = [Query(f"Q-{i}", "S01", "SUBJ-1", date(2026, 2, 20)) for i in range(20)]
    _, withheld, _ = evaluate_site_queries("2026-02", sites["S01"], queries, protocol, date(2026, 2, 28))
    assert withheld is True

    # Resolving 10 leaves 10 open -> still withheld until < 10
    for q in queries[:10]:
        q.status = QueryStatus.RESOLVED
        q.resolved_date = date(2026, 3, 5)
    _, withheld_mar, _ = evaluate_site_queries("2026-03", sites["S01"], queries, protocol, date(2026, 3, 31))
    assert withheld_mar is True

    # Resolving 1 more leaves 9 open -> released
    queries[10].status = QueryStatus.RESOLVED
    queries[10].resolved_date = date(2026, 4, 2)
    _, withheld_apr, _ = evaluate_site_queries("2026-04", sites["S01"], queries, protocol, date(2026, 4, 30))
    assert withheld_apr is False
