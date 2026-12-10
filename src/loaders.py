"""JSON and CSV loaders with schema and data validation."""

from __future__ import annotations

import csv
import json
from datetime import date
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .models import (
    Protocol,
    Site,
    SiteStatus,
    Subject,
    ValidationError,
    VisitDefinition,
)


def parse_date(value: Any, field_name: str) -> date:
    """Parse an ISO YYYY-MM-DD date string into a date object."""
    if isinstance(value, date):
        return value
    if not isinstance(value, str) or not value.strip():
        raise ValidationError(f"Missing or invalid date for '{field_name}': {value!r}")
    try:
        return date.fromisoformat(value.strip())
    except ValueError as exc:
        raise ValidationError(
            f"Invalid ISO date format for '{field_name}': {value!r} (expected YYYY-MM-DD)"
        ) from exc


def parse_optional_date(value: Any, field_name: str) -> Optional[date]:
    """Parse an optional ISO date string; return None when blank."""
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    return parse_date(value, field_name)


def _require_float(value: Any, field_name: str) -> float:
    try:
        return float(value)
    except (TypeError, ValueError) as exc:
        raise ValidationError(f"Invalid float for '{field_name}': {value!r}") from exc


def _require_int(value: Any, field_name: str) -> int:
    try:
        return int(value)
    except (TypeError, ValueError) as exc:
        raise ValidationError(f"Invalid integer for '{field_name}': {value!r}") from exc


def load_protocol(path: str | Path) -> Protocol:
    """Load and validate protocol configuration from a JSON file."""
    file_path = Path(path)
    if not file_path.exists():
        raise ValidationError(f"Protocol file not found: {file_path}")

    with file_path.open("r", encoding="utf-8") as fh:
        raw = json.load(fh)

    for req in ("protocol_id", "title", "trial_cap", "visit_schedule", "allocation_sequences"):
        if req not in raw:
            raise ValidationError(f"Protocol JSON missing required key: '{req}'")

    lab_ranges: Dict[str, Tuple[float, float]] = {}
    for lab_name, bounds in raw.get("lab_ranges", {}).items():
        if not isinstance(bounds, list) or len(bounds) != 2:
            raise ValidationError(f"Invalid lab range for '{lab_name}': {bounds!r}")
        low, high = _require_float(bounds[0], f"{lab_name}.min"), _require_float(
            bounds[1], f"{lab_name}.max"
        )
        if low > high:
            raise ValidationError(f"Lab range min > max for '{lab_name}': {low} > {high}")
        lab_ranges[lab_name] = (low, high)

    visit_schedule: List[VisitDefinition] = []
    for item in raw["visit_schedule"]:
        visit_schedule.append(
            VisitDefinition(
                visit_code=str(item["visit_code"]),
                day_offset=_require_int(item["day_offset"], "day_offset"),
                window_minus=_require_int(item["window_minus"], "window_minus"),
                window_plus=_require_int(item["window_plus"], "window_plus"),
                subject_reimbursement=_require_float(
                    item["subject_reimbursement"], "subject_reimbursement"
                ),
                site_fee=_require_float(item["site_fee"], "site_fee"),
                is_eos=bool(item.get("is_eos", False)),
            )
        )
    visit_schedule.sort(key=lambda v: v.day_offset)

    return Protocol(
        protocol_id=str(raw["protocol_id"]),
        title=str(raw["title"]),
        trial_cap=_require_int(raw["trial_cap"], "trial_cap"),
        min_age=_require_int(raw.get("min_age", 18), "min_age"),
        max_age=_require_int(raw.get("max_age", 65), "max_age"),
        min_bmi=_require_float(raw.get("min_bmi", 18.5), "min_bmi"),
        max_bmi=_require_float(raw.get("max_bmi", 35.0), "max_bmi"),
        other_trial_exclusion_days=_require_int(
            raw.get("other_trial_exclusion_days", 90), "other_trial_exclusion_days"
        ),
        rescreen_wait_days=_require_int(raw.get("rescreen_wait_days", 30), "rescreen_wait_days"),
        max_rescreens=_require_int(raw.get("max_rescreens", 1), "max_rescreens"),
        consent_valid_days=_require_int(raw.get("consent_valid_days", 14), "consent_valid_days"),
        missed_grace_days=_require_int(raw.get("missed_grace_days", 7), "missed_grace_days"),
        consecutive_missed_ltfu=_require_int(
            raw.get("consecutive_missed_ltfu", 2), "consecutive_missed_ltfu"
        ),
        et_window_days=_require_int(raw.get("et_window_days", 14), "et_window_days"),
        travel_rate_per_km=_require_float(
            raw.get("travel_rate_per_km", 10.0), "travel_rate_per_km"
        ),
        travel_cap_per_visit=_require_float(
            raw.get("travel_cap_per_visit", 800.0), "travel_cap_per_visit"
        ),
        site_oow_payment_ratio=_require_float(
            raw.get("site_oow_payment_ratio", 0.80), "site_oow_payment_ratio"
        ),
        site_holdback_ratio=_require_float(
            raw.get("site_holdback_ratio", 0.10), "site_holdback_ratio"
        ),
        site_tds_ratio=_require_float(raw.get("site_tds_ratio", 0.10), "site_tds_ratio"),
        site_screening_fee=_require_float(
            raw.get("site_screening_fee", 2500.0), "site_screening_fee"
        ),
        site_screen_failure_limit_per_site=_require_int(
            raw.get("site_screen_failure_limit_per_site", 5),
            "site_screen_failure_limit_per_site",
        ),
        query_resolution_days=_require_int(
            raw.get("query_resolution_days", 15), "query_resolution_days"
        ),
        query_overdue_deduction=_require_float(
            raw.get("query_overdue_deduction", 500.0), "query_overdue_deduction"
        ),
        query_withhold_threshold=_require_int(
            raw.get("query_withhold_threshold", 20), "query_withhold_threshold"
        ),
        query_release_threshold=_require_int(
            raw.get("query_release_threshold", 10), "query_release_threshold"
        ),
        subject_fy_flag_threshold=_require_float(
            raw.get("subject_fy_flag_threshold", 50000.0), "subject_fy_flag_threshold"
        ),
        lab_ranges=lab_ranges,
        excluded_conditions=[str(c).strip().lower() for c in raw.get("excluded_conditions", [])],
        visit_schedule=visit_schedule,
        allocation_sequences={
            str(k): [str(arm) for arm in v] for k, v in raw["allocation_sequences"].items()
        },
    )


def load_sites(path: str | Path) -> Dict[str, Site]:
    """Load and validate trial sites from a CSV file."""
    file_path = Path(path)
    if not file_path.exists():
        raise ValidationError(f"Sites file not found: {file_path}")

    sites: Dict[str, Site] = {}
    with file_path.open("r", encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        required_cols = {"site_id", "name", "enrolment_cap", "activation_date", "irb_expiry_date"}
        if not reader.fieldnames or not required_cols.issubset(set(reader.fieldnames)):
            raise ValidationError(
                f"Sites CSV missing required columns: {sorted(required_cols)}"
            )

        for idx, row in enumerate(reader, start=2):
            site_id = (row.get("site_id") or "").strip()
            if not site_id:
                raise ValidationError(f"Sites CSV row {idx}: missing site_id")
            if site_id in sites:
                raise ValidationError(f"Duplicate site_id in CSV: '{site_id}'")

            cap = _require_int(row.get("enrolment_cap"), "enrolment_cap")
            if cap < 0:
                raise ValidationError(f"Site '{site_id}': enrolment_cap cannot be negative")

            status_raw = (row.get("status") or "ACTIVE").strip().upper()
            try:
                status = SiteStatus(status_raw)
            except ValueError as exc:
                raise ValidationError(
                    f"Site '{site_id}': invalid status '{status_raw}'"
                ) from exc

            sites[site_id] = Site(
                site_id=site_id,
                name=(row.get("name") or "").strip(),
                enrolment_cap=cap,
                activation_date=parse_date(row.get("activation_date"), "activation_date"),
                irb_expiry_date=parse_date(row.get("irb_expiry_date"), "irb_expiry_date"),
                status=status,
            )
    return sites


def _parse_kv_labs(raw_labs: str) -> Dict[str, float]:
    """Parse semicolon-separated key=value lab pairs (e.g. 'hb=13.2;alt=28')."""
    labs: Dict[str, float] = {}
    if not raw_labs or not raw_labs.strip():
        return labs
    for pair in raw_labs.split(";"):
        pair = pair.strip()
        if not pair:
            continue
        if "=" not in pair:
            raise ValidationError(f"Malformed lab entry '{pair}' (expected key=value)")
        k, v = pair.split("=", 1)
        labs[k.strip().lower()] = _require_float(v.strip(), f"lab.{k.strip()}")
    return labs


def load_subjects(path: str | Path) -> Dict[str, Subject]:
    """Load and validate subject baseline records from a CSV file."""
    file_path = Path(path)
    if not file_path.exists():
        raise ValidationError(f"Subjects file not found: {file_path}")

    subjects: Dict[str, Subject] = {}
    with file_path.open("r", encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        required_cols = {"subject_id", "site_id", "sex", "age", "bmi", "consent_date"}
        if not reader.fieldnames or not required_cols.issubset(set(reader.fieldnames)):
            raise ValidationError(
                f"Subjects CSV missing required columns: {sorted(required_cols)}"
            )

        for idx, row in enumerate(reader, start=2):
            subject_id = (row.get("subject_id") or "").strip()
            if not subject_id:
                raise ValidationError(f"Subjects CSV row {idx}: missing subject_id")
            if subject_id in subjects:
                raise ValidationError(f"Duplicate subject_id in CSV: '{subject_id}'")

            sex = (row.get("sex") or "").strip().upper()
            if sex not in {"M", "F"}:
                raise ValidationError(f"Subject '{subject_id}': sex must be 'M' or 'F', got {sex!r}")

            cond_raw = (row.get("conditions") or "").strip()
            conditions = [c.strip().lower() for c in cond_raw.split(";") if c.strip()]

            subjects[subject_id] = Subject(
                subject_id=subject_id,
                site_id=(row.get("site_id") or "").strip(),
                sex=sex,
                age=_require_int(row.get("age"), "age"),
                bmi=_require_float(row.get("bmi"), "bmi"),
                consent_date=parse_date(row.get("consent_date"), "consent_date"),
                distance_km=_require_float(row.get("distance_km") or 0.0, "distance_km"),
                lab_values=_parse_kv_labs(row.get("lab_values") or ""),
                conditions=conditions,
                last_other_trial_date=parse_optional_date(
                    row.get("last_other_trial_date"), "last_other_trial_date"
                ),
            )
    return subjects


def load_events(path: str | Path) -> List[Dict[str, Any]]:
    """Load chronological trial events from a JSON file."""
    file_path = Path(path)
    if not file_path.exists():
        raise ValidationError(f"Events file not found: {file_path}")
    with file_path.open("r", encoding="utf-8") as fh:
        events = json.load(fh)
    if not isinstance(events, list):
        raise ValidationError("Events JSON must be a list of event objects")
    for idx, ev in enumerate(events):
        if "event_type" not in ev or "event_date" not in ev:
            raise ValidationError(f"Event index {idx} missing 'event_type' or 'event_date'")
        parse_date(ev["event_date"], f"events[{idx}].event_date")
    return sorted(events, key=lambda e: (e["event_date"], e.get("sequence", 0)))
