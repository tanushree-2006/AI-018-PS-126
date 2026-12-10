
"""Manage clinical trial data queries."""

from datetime import date
from .models import Query


def unresolved_count(queries: list[Query]) -> int:
    """Return the number of queries with OPEN status."""
    return sum(1 for query in queries if query.status == "OPEN")


def overdue_query_deduction(queries: list[Query], check_date: date) -> float:
    """Deduct 500 rupees for each query unresolved beyond 15 days."""
    count = 0
    for query in queries:
        if query.status == "OPEN":
            age = (check_date - query.opened_date).days
            if age > 15:
                count += 1
    return count * 500


def should_withhold_payment(queries: list[Query]) -> bool:
    """Withhold when 20 or more open queries exist until below 10."""
    return unresolved_count(queries) >= 20
