"""Lightweight local web dashboard for viewing PS-126 trial outputs (stdlib only)."""

from __future__ import annotations

import html
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import List, Tuple

from .main import TrialEngine
from .reports import (
    generate_deviation_log,
    generate_enrolment_dashboard,
    generate_visit_calendar,
)

STATUS_CLASSES = {
    "ACTIVE": "ok",
    "IN_WINDOW": "ok",
    "EARLY_TERMINATION": "info",
    "OUT_OF_WINDOW": "warn",
    "SCHEDULED": "neutral",
    "CANCELLED": "muted",
    "MISSED": "bad",
    "ON_HOLD": "warn",
    "FOR_AUDIT": "bad",
}


def _format_cell(val: object, align: str) -> str:
    text = str(val)
    if text in STATUS_CLASSES:
        cls = STATUS_CLASSES[text]
        return f"<td class='{align}'><span class='badge badge-{cls}'>{html.escape(text)}</span></td>"
    if text in ("True", "False"):
        cls = "ok" if text == "True" else "muted"
        label = "Yes" if text == "True" else "No"
        return f"<td class='{align}'><span class='badge badge-{cls}'>{label}</span></td>"
    return f"<td class='{align}'>{html.escape(text)}</td>"


def _render_table(columns: List[Tuple[str, str]], rows: List[List[object]]) -> str:
    if not rows:
        return "<p class='empty'>No records.</p>"
    ths = "".join(f"<th class='{align}'>{html.escape(title)}</th>" for title, align in columns)
    trs = []
    for row in rows:
        tds = "".join(_format_cell(cell, columns[i][1]) for i, cell in enumerate(row))
        trs.append(f"<tr>{tds}</tr>")
    return (
        "<div class='table-wrap'>"
        f"<table><thead><tr>{ths}</tr></thead><tbody>{''.join(trs)}</tbody></table>"
        "</div>"
    )


def render_dashboard_html(engine: TrialEngine) -> str:
    """Render the full HTML summary page from the current TrialEngine state."""
    enrolment = generate_enrolment_dashboard(engine.sites, engine.subjects)
    visits = generate_visit_calendar(engine.subjects)
    deviations = generate_deviation_log(engine.subjects)

    total_enrolled = sum(s.enrolled_count for s in engine.sites.values())
    total_site_net = sum(s.net_payable for s in engine.site_statements)
    total_subj_net = sum(p.total_amount for p in engine.subject_payments)

    enrol_table = _render_table(
        [
            ("Site", "left nowrap"),
            ("Name", "left"),
            ("Status", "center"),
            ("Enrolled", "num"),
            ("Cap", "num"),
            ("Screen Fail", "num"),
            ("Withdrawn", "num"),
            ("LTFU", "num"),
            ("Withheld", "center"),
        ],
        [
            [
                r["site_id"],
                r["site_name"],
                r["site_status"],
                r["enrolled_count"],
                r["enrolment_cap"],
                r["screen_failed"],
                r["withdrawn"],
                r["lost_to_follow_up"],
                r["payment_withheld"],
            ]
            for r in enrolment
        ],
    )

    site_pay_table = _render_table(
        [
            ("Cycle", "center nowrap"),
            ("Site", "left nowrap"),
            ("Visit Fees", "num"),
            ("Screening", "num"),
            ("Holdback", "num"),
            ("Query Ded.", "num"),
            ("TDS", "num"),
            ("Net Payable", "num"),
            ("Withheld", "center"),
            ("Rolled Forward", "left"),
        ],
        [
            [
                s.cycle,
                s.site_id,
                f"₹{s.gross_visit_fees:,.2f}",
                f"₹{s.screening_fees:,.2f}",
                f"₹{s.holdback_amount:,.2f}",
                f"₹{s.query_deductions:,.2f}",
                f"₹{s.tds_amount:,.2f}",
                f"₹{s.net_payable:,.2f}",
                s.withheld,
                ", ".join(s.rolled_forward_visit_keys) or "-",
            ]
            for s in engine.site_statements
        ],
    )

    subj_pay_table = _render_table(
        [
            ("Cycle", "center nowrap"),
            ("Subject", "left nowrap"),
            ("Site", "center nowrap"),
            ("Visit", "left nowrap"),
            ("Date", "center nowrap"),
            ("Visit Amt", "num"),
            ("Travel Amt", "num"),
            ("Total", "num"),
            ("FY Cumul.", "num"),
            ("FY >50k", "center"),
        ],
        [
            [
                p.cycle,
                p.subject_id,
                p.site_id,
                p.visit_code,
                p.visit_date.isoformat(),
                f"₹{p.visit_amount:,.2f}",
                f"₹{p.travel_amount:,.2f}",
                f"₹{p.total_amount:,.2f}",
                f"₹{p.fy_cumulative:,.2f}",
                p.fy_threshold_flagged,
            ]
            for p in engine.subject_payments
        ],
    )

    visit_table = _render_table(
        [
            ("Subject", "left nowrap"),
            ("Number", "left nowrap"),
            ("Site", "center nowrap"),
            ("Visit", "left nowrap"),
            ("Target", "center nowrap"),
            ("Allowed Window", "center nowrap"),
            ("Actual", "center nowrap"),
            ("Status", "center"),
            ("SDV", "center"),
        ],
        [
            [
                v["subject_id"],
                v["subject_number"],
                v["site_id"],
                v["visit_code"],
                v["target_date"],
                f"{v['window_start']} → {v['window_end']}",
                v["actual_date"] or "-",
                v["status"],
                v["sdv_verified"],
            ]
            for v in visits
        ],
    )

    dev_table = _render_table(
        [
            ("ID", "left nowrap"),
            ("Subject", "left nowrap"),
            ("Site", "center nowrap"),
            ("Date", "center nowrap"),
            ("Severity", "center"),
            ("Visit", "left nowrap"),
            ("PI Ack Req", "center"),
            ("PI Acked", "center"),
        ],
        [
            [
                d["deviation_id"],
                d["subject_id"],
                d["site_id"],
                d["deviation_date"],
                d["severity"],
                d["visit_code"] or "-",
                d["pi_ack_required"],
                d["pi_acknowledged"],
            ]
            for d in deviations
        ],
    )

    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>PS-126 Clinical Trial Engine</title>
  <style>
    * {{ box-sizing: border-box; }}
    body {{
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      margin: 0;
      padding: 2rem 1.5rem;
      background: #f1f5f9;
      color: #0f172a;
      line-height: 1.45;
    }}
    .container {{ max-width: 1200px; margin: 0 auto; }}
    .header {{ margin-bottom: 1.5rem; }}
    h1 {{ margin: 0 0 0.25rem 0; font-size: 1.6rem; font-weight: 700; }}
    .sub {{ color: #475569; font-size: 0.95rem; }}
    .kpi-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
      gap: 1rem;
      margin-bottom: 1.5rem;
    }}
    .kpi {{
      background: #fff;
      border: 1px solid #e2e8f0;
      border-radius: 10px;
      padding: 1rem 1.25rem;
      box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04);
    }}
    .kpi-label {{ font-size: 0.78rem; text-transform: uppercase; letter-spacing: 0.04em; color: #64748b; font-weight: 600; }}
    .kpi-value {{ font-size: 1.4rem; font-weight: 700; margin-top: 0.25rem; font-variant-numeric: tabular-nums; }}
    .card {{
      background: #fff;
      border: 1px solid #e2e8f0;
      border-radius: 10px;
      padding: 1.25rem 1.5rem;
      margin-bottom: 1.25rem;
      box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04);
    }}
    h2 {{ margin: 0 0 0.9rem 0; font-size: 1.05rem; font-weight: 600; color: #1e293b; }}
    .table-wrap {{ overflow-x: auto; }}
    table {{ width: 100%; border-collapse: collapse; font-size: 0.875rem; }}
    th, td {{ padding: 0.6rem 0.75rem; border-bottom: 1px solid #e2e8f0; vertical-align: middle; }}
    th {{
      background: #f8fafc;
      font-weight: 600;
      color: #475569;
      font-size: 0.78rem;
      text-transform: uppercase;
      letter-spacing: 0.03em;
      border-top: 1px solid #e2e8f0;
    }}
    tbody tr:hover {{ background: #f8fafc; }}
    tbody tr:last-child td {{ border-bottom: none; }}
    .left {{ text-align: left; }}
    .center {{ text-align: center; white-space: nowrap; }}
    .num {{ text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; }}
    .nowrap {{ white-space: nowrap; }}
    .badge {{
      display: inline-block;
      padding: 0.18rem 0.55rem;
      border-radius: 9999px;
      font-size: 0.75rem;
      font-weight: 600;
      letter-spacing: 0.02em;
    }}
    .badge-ok {{ background: #dcfce7; color: #166534; }}
    .badge-info {{ background: #dbeafe; color: #1e40af; }}
    .badge-warn {{ background: #fef3c7; color: #92400e; }}
    .badge-bad {{ background: #fee2e2; color: #991b1b; }}
    .badge-neutral {{ background: #e2e8f0; color: #334155; }}
    .badge-muted {{ background: #f1f5f9; color: #64748b; }}
    .empty {{ color: #64748b; font-style: italic; margin: 0.25rem 0 0 0; }}
  </style>
</head>
<body>
  <div class="container">
    <div class="header">
      <h1>{html.escape(engine.protocol.protocol_id)} — {html.escape(engine.protocol.title)}</h1>
      <div class="sub">Team AI-018 | Trial Cap: {total_enrolled}/{engine.protocol.trial_cap} | Rejected Events: {len(engine.rejected_events)}</div>
    </div>
    <div class="kpi-grid">
      <div class="kpi"><div class="kpi-label">Enrolled Subjects</div><div class="kpi-value">{total_enrolled} / {engine.protocol.trial_cap}</div></div>
      <div class="kpi"><div class="kpi-label">Active Sites</div><div class="kpi-value">{len(engine.sites)}</div></div>
      <div class="kpi"><div class="kpi-label">Site Net Payable</div><div class="kpi-value">₹{total_site_net:,.2f}</div></div>
      <div class="kpi"><div class="kpi-label">Subject Payouts</div><div class="kpi-value">₹{total_subj_net:,.2f}</div></div>
    </div>
    <div class="card"><h2>Enrolment Dashboard</h2>{enrol_table}</div>
    <div class="card"><h2>Site Payment Statements</h2>{site_pay_table}</div>
    <div class="card"><h2>Subject Reimbursements</h2>{subj_pay_table}</div>
    <div class="card"><h2>Visit Calendar</h2>{visit_table}</div>
    <div class="card"><h2>Deviation Log</h2>{dev_table}</div>
  </div>
</body>
</html>"""


def serve_dashboard(engine: TrialEngine, host: str = "127.0.0.1", port: int = 8080) -> None:
    """Start a local HTTP server rendering the trial dashboard."""
    body = render_dashboard_html(engine).encode("utf-8")

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format: str, *args) -> None:
            return

    server = HTTPServer((host, port), Handler)
    print(f"PS-126 Dashboard running at http://{host}:{port}")
    server.serve_forever()
