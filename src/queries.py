"""Query ageing, overdue deductions, and payment withholding rules (BR-10)."""

from __future__ import annotations

from datetime import date
from typing import List, Optional, Tuple

from .models import Protocol, Query, QueryStatus, Site


def count_open_queries(queries: List[Query], site_id: str, as_of: date) -> int:
    """Return the number of open queries for `site_id` as of `as_of`."""
    return sum(
        1
        for q in queries
        if q.site_id == site_id
        and q.opened_date <= as_of
        and (
            q.status == QueryStatus.OPEN
            or (q.resolved_date is not None and q.resolved_date > as_of)
        )
    )


def evaluate_site_queries(
    cycle: str,
    site: Site,
    queries: List[Query],
    protocol: Protocol,
    end_dt: date,
) -> Tuple[float, bool, Optional[str]]:
    """Compute query ageing deductions and withholding status for a site (BR-10)."""
    site_queries = [q for q in queries if q.site_id == site.site_id and q.opened_date <= end_dt]
    open_count = count_open_queries(queries, site.site_id, end_dt)

    if open_count >= protocol.query_withhold_threshold:
        site.payment_withheld = True
    elif site.payment_withheld and open_count < protocol.query_release_threshold:
        site.payment_withheld = False

    deductions = 0.0
    for q in site_queries:
        if q.deduction_applied_cycle is not None:
            continue
        effective_end = (
            q.resolved_date
            if (q.status == QueryStatus.RESOLVED and q.resolved_date and q.resolved_date <= end_dt)
            else end_dt
        )
        age_days = (effective_end - q.opened_date).days
        if age_days > protocol.query_resolution_days:
            deductions += protocol.query_overdue_deduction
            q.deduction_applied_cycle = cycle

    reason = (
        f"Open queries ({open_count}) triggered withholding threshold"
        if site.payment_withheld
        else None
    )
    return round(deductions, 2), site.payment_withheld, reason
