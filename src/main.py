"""TrialEngine orchestrator enforcing BR-12 precedence and CLI entry point."""

from __future__ import annotations

import argparse
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Tuple

from .deviations import acknowledge_pi_deviations, record_deviation, resolve_site_capa
from .loaders import load_events, load_protocol, load_sites, load_subjects, parse_date
from .models import (
    Deviation,
    DeviationSeverity,
    Protocol,
    Query,
    QueryStatus,
    RuleViolationError,
    Site,
    SitePaymentStatement,
    Subject,
    SubjectPaymentLine,
)
from .payments import process_site_payments, process_subject_payments
from .randomisation import RandomisationAllocator
from .reports import export_all_reports, generate_enrolment_dashboard
from .screening import screen_subject
from .visits import generate_visit_schedule, mark_missed_visits, record_visit
from .withdrawals import withdraw_subject


@dataclass
class TrialEngine:
    """Central clinical trial engine executing events in BR-12 precedence order."""

    protocol: Protocol
    sites: Dict[str, Site]
    subjects: Dict[str, Subject]
    allocator: RandomisationAllocator = field(init=False)
    queries: List[Query] = field(default_factory=list)
    subject_payments: List[SubjectPaymentLine] = field(default_factory=list)
    site_statements: List[SitePaymentStatement] = field(default_factory=list)
    fy_totals: Dict[Tuple[str, str], float] = field(default_factory=dict)
    paid_screen_subjects: set[str] = field(default_factory=set)
    rejected_events: List[Dict[str, str]] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.allocator = RandomisationAllocator(self.protocol)

    def process_event(self, event: Dict[str, Any], strict: bool = False) -> None:
        """Dispatch a single trial event according to BR-12 precedence."""
        ev_type = event["event_type"].upper()
        ev_date = parse_date(event["event_date"], "event_date")

        try:
            if ev_type == "SCREEN":
                subj = self.subjects[event["subject_id"]]
                site = self.sites[subj.site_id]
                screen_subject(
                    subj,
                    site,
                    self.sites,
                    self.protocol,
                    ev_date,
                    updated_labs=event.get("updated_labs"),
                )
            elif ev_type == "RANDOMISE":
                subj = self.subjects[event["subject_id"]]
                site = self.sites[subj.site_id]
                new_consent = (
                    parse_date(event["new_consent_date"], "new_consent_date")
                    if event.get("new_consent_date")
                    else None
                )
                self.allocator.randomise_subject(
                    subj, site, self.sites, ev_date, new_consent_date=new_consent
                )
                generate_visit_schedule(subj, self.protocol)
            elif ev_type == "VISIT":
                subj = self.subjects[event["subject_id"]]
                record_visit(
                    subj,
                    event["visit_code"],
                    ev_date,
                    self.protocol,
                    sdv_verified=bool(event.get("sdv_verified", False)),
                )
            elif ev_type == "CHECK_MISSED":
                for subj in self.subjects.values():
                    mark_missed_visits(subj, ev_date, self.protocol)
            elif ev_type == "DEVIATION":
                subj = self.subjects[event["subject_id"]]
                site = self.sites[subj.site_id]
                dev = Deviation(
                    deviation_id=event["deviation_id"],
                    subject_id=subj.subject_id,
                    site_id=site.site_id,
                    deviation_date=ev_date,
                    severity=DeviationSeverity(event["severity"].upper()),
                    description=event.get("description", ""),
                    visit_code=event.get("visit_code"),
                )
                record_deviation(subj, site, self.subjects, dev, self.protocol)
            elif ev_type == "PI_ACK":
                subj = self.subjects[event["subject_id"]]
                acknowledge_pi_deviations(subj, ev_date)
            elif ev_type == "RESOLVE_CAPA":
                site = self.sites[event["site_id"]]
                resolve_site_capa(site, ev_date)
            elif ev_type == "SDV_VERIFY":
                subj = self.subjects[event["subject_id"]]
                visit_code = event["visit_code"]
                matched = next((v for v in subj.visits if v.visit_code == visit_code), None)
                if matched is None:
                    raise RuleViolationError(
                        f"Visit '{visit_code}' not found for subject '{subj.subject_id}'"
                    )
                matched.sdv_verified = True
            elif ev_type == "RELEASE_HOLDBACK":
                site = self.sites[event["site_id"]]
                site.holdback_released = True
            elif ev_type == "WITHDRAW":
                subj = self.subjects[event["subject_id"]]
                withdraw_subject(subj, ev_date, event.get("reason", "Subject request"), self.protocol)
            elif ev_type == "QUERY_OPEN":
                self.queries.append(
                    Query(
                        query_id=event["query_id"],
                        site_id=event["site_id"],
                        subject_id=event["subject_id"],
                        opened_date=ev_date,
                    )
                )
            elif ev_type == "QUERY_RESOLVE":
                for q in self.queries:
                    if q.query_id == event["query_id"]:
                        q.status = QueryStatus.RESOLVED
                        q.resolved_date = ev_date
                        break
            elif ev_type == "PAYMENT_CYCLE":
                cycle = event["cycle"]
                self.subject_payments.extend(
                    process_subject_payments(cycle, self.subjects, self.protocol, self.fy_totals)
                )
                self.site_statements.extend(
                    process_site_payments(
                        cycle,
                        self.sites,
                        self.subjects,
                        self.queries,
                        self.protocol,
                        self.paid_screen_subjects,
                    )
                )
            else:
                raise RuleViolationError(f"Unsupported event_type: {ev_type}")
        except RuleViolationError as exc:
            if strict:
                raise
            self.rejected_events.append(
                {
                    "event_type": ev_type,
                    "event_date": ev_date.isoformat(),
                    "subject_id": str(event.get("subject_id", "")),
                    "reason": str(exc),
                }
            )

    def run(self, events: List[Dict[str, Any]], strict: bool = False) -> None:
        """Process a chronological list of events."""
        for event in events:
            self.process_event(event, strict=strict)


def main() -> None:
    parser = argparse.ArgumentParser(description="PS-126 Clinical Trial Engine")
    parser.add_argument("--protocol", default="data/protocol.json", help="Path to protocol JSON")
    parser.add_argument("--sites", default="data/sites.csv", help="Path to sites CSV")
    parser.add_argument("--subjects", default="data/subjects.csv", help="Path to subjects CSV")
    parser.add_argument("--events", default="data/events.json", help="Path to events JSON")
    parser.add_argument("--out", default="outputs", help="Output directory for CSV reports")
    parser.add_argument("--serve", action="store_true", help="Start local web dashboard")
    parser.add_argument("--port", type=int, default=8080, help="Port for local web dashboard")
    args = parser.parse_args()

    protocol = load_protocol(args.protocol)
    sites = load_sites(args.sites)
    subjects = load_subjects(args.subjects)
    events = load_events(args.events)

    engine = TrialEngine(protocol=protocol, sites=sites, subjects=subjects)
    engine.run(events, strict=False)

    export_all_reports(
        args.out,
        engine.sites,
        engine.subjects,
        engine.subject_payments,
        engine.site_statements,
        rejected_events=engine.rejected_events,
    )

    print(f"Protocol: {protocol.protocol_id} - {protocol.title}")
    print("Enrolment Dashboard:")
    for row in generate_enrolment_dashboard(engine.sites, engine.subjects):
        print(
            f"  {row['site_id']} ({row['site_status']}): "
            f"{row['enrolled_count']}/{row['enrolment_cap']} enrolled | "
            f"SF={row['screen_failed']} | WD={row['withdrawn']} | LTFU={row['lost_to_follow_up']}"
        )
    print(f"Subject payment lines: {len(engine.subject_payments)}")
    print(f"Site payment statements: {len(engine.site_statements)}")
    print(f"Rejected/blocked events logged: {len(engine.rejected_events)}")
    print(f"Reports written to: {Path(args.out).resolve()}")

    if args.serve:
        from .dashboard import serve_dashboard

        serve_dashboard(engine, port=args.port)


if __name__ == "__main__":
    main()
