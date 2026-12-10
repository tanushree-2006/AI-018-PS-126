"""Subject reimbursements, site payments, query ageing, and monthly cycles (BR-08..BR-11)."""

from __future__ import annotations

import calendar
from datetime import date
from typing import Dict, List, Tuple

from .models import (
    Protocol,
    Query,
    QueryStatus,
    Site,
    SitePaymentStatement,
    Subject,
    SubjectPaymentLine,
    SubjectStatus,
    VisitStatus,
)

ELIGIBLE_PAID_VISIT_STATUSES = (
    VisitStatus.IN_WINDOW,
    VisitStatus.OUT_OF_WINDOW,
    VisitStatus.EARLY_TERMINATION,
)


def cycle_end_date(cycle: str) -> date:
    """Return the last calendar day for a 'YYYY-MM' cycle string."""
    year_s, month_s = cycle.split("-", 1)
    year, month = int(year_s), int(month_s)
    last_day = calendar.monthrange(year, month)[1]
    return date(year, month, last_day)


def financial_year_key(d: date) -> str:
    """Return Indian Financial Year label (e.g. 'FY2026-27' for Apr 2026..Mar 2027)."""
    start_year = d.year if d.month >= 4 else d.year - 1
    return f"FY{start_year}-{str(start_year + 1)[-2:]}"


def calculate_travel_reimbursement(distance_km: float, protocol: Protocol) -> float:
    """Calculate one-way travel reimbursement at ₹10/km capped at ₹800/visit (BR-08)."""
    raw = max(0.0, distance_km) * protocol.travel_rate_per_km
    return round(min(raw, protocol.travel_cap_per_visit), 2)


def process_subject_payments(
    cycle: str,
    subjects: Dict[str, Subject],
    protocol: Protocol,
    fy_totals: Dict[Tuple[str, str], float],
) -> List[SubjectPaymentLine]:
    """Calculate subject reimbursements for SDV-verified completed visits in `cycle` (BR-08, BR-11)."""
    end_dt = cycle_end_date(cycle)
    lines: List[SubjectPaymentLine] = []

    for subject in subjects.values():
        travel_amt = calculate_travel_reimbursement(subject.distance_km, protocol)
        for visit in subject.visits:
            if (
                visit.status not in ELIGIBLE_PAID_VISIT_STATUSES
                or visit.actual_date is None
                or visit.actual_date > end_dt
                or not visit.sdv_verified
                or visit.subject_paid_cycle is not None
            ):
                continue

            visit_amt = round(visit.subject_reimbursement, 2)
            total_amt = round(visit_amt + travel_amt, 2)
            fy = financial_year_key(visit.actual_date)
            key = (subject.subject_id, fy)
            fy_totals[key] = round(fy_totals.get(key, 0.0) + total_amt, 2)
            flagged = fy_totals[key] > protocol.subject_fy_flag_threshold

            visit.subject_paid_cycle = cycle
            lines.append(
                SubjectPaymentLine(
                    cycle=cycle,
                    subject_id=subject.subject_id,
                    site_id=subject.site_id,
                    visit_code=visit.visit_code,
                    visit_date=visit.actual_date,
                    visit_amount=visit_amt,
                    travel_amount=travel_amt,
                    total_amount=total_amt,
                    fy_cumulative=fy_totals[key],
                    fy_threshold_flagged=flagged,
                )
            )
    return lines


def _evaluate_site_queries(
    cycle: str,
    site: Site,
    queries: List[Query],
    protocol: Protocol,
    end_dt: date,
) -> Tuple[float, bool, str | None]:
    """Compute query ageing deductions and withholding status for a site (BR-10)."""
    site_queries = [q for q in queries if q.site_id == site.site_id and q.opened_date <= end_dt]

    open_count = sum(
        1
        for q in site_queries
        if q.status == QueryStatus.OPEN
        or (q.resolved_date is not None and q.resolved_date > end_dt)
    )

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


def process_site_payments(
    cycle: str,
    sites: Dict[str, Site],
    subjects: Dict[str, Subject],
    queries: List[Query],
    protocol: Protocol,
    paid_screen_subjects: set[str],
) -> List[SitePaymentStatement]:
    """Calculate monthly site payment statements with SDV, holdback, queries, and TDS (BR-09..BR-11)."""
    end_dt = cycle_end_date(cycle)
    statements: List[SitePaymentStatement] = []

    for site in sites.values():
        site_subjects = [s for s in subjects.values() if s.site_id == site.site_id]
        gross_visits = 0.0
        paid_keys: List[str] = []
        rolled_keys: List[str] = []

        for subj in site_subjects:
            for visit in subj.visits:
                if (
                    visit.status not in ELIGIBLE_PAID_VISIT_STATUSES
                    or visit.actual_date is None
                    or visit.actual_date > end_dt
                    or visit.site_paid_cycle is not None
                ):
                    continue
                vkey = f"{subj.subject_id}:{visit.visit_code}"
                if not visit.sdv_verified:
                    rolled_keys.append(vkey)
                    continue
                ratio = (
                    protocol.site_oow_payment_ratio
                    if visit.status == VisitStatus.OUT_OF_WINDOW
                    else 1.0
                )
                gross_visits += visit.site_fee * ratio
                paid_keys.append(vkey)

        screening_fees = 0.0
        newly_paid_screens: List[str] = []
        for subj in site_subjects:
            if subj.subject_id in paid_screen_subjects or not subj.screenings:
                continue
            first_screen = subj.screenings[0]
            if first_screen.screen_date > end_dt:
                continue
            if subj.status == SubjectStatus.SCREEN_FAILED:
                if site.screen_failure_paid_count >= protocol.site_screen_failure_limit_per_site:
                    continue
                site.screen_failure_paid_count += 1
            screening_fees += protocol.site_screening_fee
            newly_paid_screens.append(subj.subject_id)

        gross_visits = round(gross_visits, 2)
        screening_fees = round(screening_fees, 2)
        gross_total = round(gross_visits + screening_fees, 2)

        holdback_ratio = 0.0 if site.holdback_released else protocol.site_holdback_ratio
        holdback_amt = round(gross_total * holdback_ratio, 2)
        query_deductions, withheld, withhold_reason = _evaluate_site_queries(
            cycle, site, queries, protocol, end_dt
        )

        if withheld:
            net_before_tds = 0.0
            tds_amt = 0.0
            net_payable = 0.0
        else:
            for subj in site_subjects:
                for visit in subj.visits:
                    vkey = f"{subj.subject_id}:{visit.visit_code}"
                    if vkey in paid_keys:
                        visit.site_paid_cycle = cycle
            paid_screen_subjects.update(newly_paid_screens)

            net_before_tds = max(0.0, round(gross_total - holdback_amt - query_deductions, 2))
            tds_amt = round(net_before_tds * protocol.site_tds_ratio, 2)
            net_payable = round(net_before_tds - tds_amt, 2)

        statements.append(
            SitePaymentStatement(
                cycle=cycle,
                site_id=site.site_id,
                gross_visit_fees=gross_visits,
                screening_fees=screening_fees,
                gross_total=gross_total,
                holdback_amount=holdback_amt,
                query_deductions=query_deductions,
                net_before_tds=net_before_tds,
                tds_amount=tds_amt,
                net_payable=net_payable,
                withheld=withheld,
                withhold_reason=withhold_reason,
                paid_visit_keys=paid_keys,
                rolled_forward_visit_keys=rolled_keys,
            )
        )
    return statements
