"""Domain models, enums, and exceptions for the PS-126 clinical trial engine."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from enum import Enum
from typing import Dict, List, Optional, Tuple


class ValidationError(ValueError):
    """Raised when input data is malformed, missing, or violates schema rules."""


class RuleViolationError(RuntimeError):
    """Raised when an operation violates a clinical trial business rule."""


class SiteStatus(str, Enum):
    PENDING = "PENDING"
    ACTIVE = "ACTIVE"
    ON_HOLD = "ON_HOLD"
    FOR_AUDIT = "FOR_AUDIT"


class SubjectStatus(str, Enum):
    SCREENING = "SCREENING"
    SCREEN_FAILED = "SCREEN_FAILED"
    ELIGIBLE = "ELIGIBLE"
    CONSENT_EXPIRED = "CONSENT_EXPIRED"
    RANDOMISED = "RANDOMISED"
    COMPLETED = "COMPLETED"
    WITHDRAWN = "WITHDRAWN"
    LOST_TO_FOLLOW_UP = "LOST_TO_FOLLOW_UP"


class VisitStatus(str, Enum):
    SCHEDULED = "SCHEDULED"
    IN_WINDOW = "IN_WINDOW"
    OUT_OF_WINDOW = "OUT_OF_WINDOW"
    MISSED = "MISSED"
    EARLY_TERMINATION = "EARLY_TERMINATION"
    CANCELLED = "CANCELLED"


class DeviationSeverity(str, Enum):
    MINOR = "MINOR"
    MAJOR = "MAJOR"


class QueryStatus(str, Enum):
    OPEN = "OPEN"
    RESOLVED = "RESOLVED"


@dataclass(frozen=True)
class VisitDefinition:
    """Protocol-level definition for a scheduled visit."""

    visit_code: str
    day_offset: int
    window_minus: int
    window_plus: int
    subject_reimbursement: float
    site_fee: float
    is_eos: bool = False


@dataclass
class Protocol:
    """Trial protocol configuration loaded from JSON."""

    protocol_id: str
    title: str
    trial_cap: int
    min_age: int = 18
    max_age: int = 65
    min_bmi: float = 18.5
    max_bmi: float = 35.0
    other_trial_exclusion_days: int = 90
    rescreen_wait_days: int = 30
    max_rescreens: int = 1
    consent_valid_days: int = 14
    missed_grace_days: int = 7
    consecutive_missed_ltfu: int = 2
    et_window_days: int = 14
    travel_rate_per_km: float = 10.0
    travel_cap_per_visit: float = 800.0
    site_oow_payment_ratio: float = 0.80
    site_holdback_ratio: float = 0.10
    site_tds_ratio: float = 0.10
    site_screening_fee: float = 2500.0
    site_screen_failure_limit_per_site: int = 5
    query_resolution_days: int = 15
    query_overdue_deduction: float = 500.0
    query_withhold_threshold: int = 20
    query_release_threshold: int = 10
    subject_fy_flag_threshold: float = 50000.0
    lab_ranges: Dict[str, Tuple[float, float]] = field(default_factory=dict)
    excluded_conditions: List[str] = field(default_factory=list)
    visit_schedule: List[VisitDefinition] = field(default_factory=list)
    allocation_sequences: Dict[str, List[str]] = field(default_factory=dict)


@dataclass
class Site:
    """Clinical trial site with enrolment caps, IRB validity, and audit state."""

    site_id: str
    name: str
    enrolment_cap: int
    activation_date: date
    irb_expiry_date: date
    status: SiteStatus = SiteStatus.ACTIVE
    enrolled_count: int = 0
    next_subject_seq: int = 1
    screen_failure_paid_count: int = 0
    payment_withheld: bool = False
    capa_required: bool = False
    holdback_released: bool = False
    audit_reason: Optional[str] = None


@dataclass
class ScreeningRecord:
    """Outcome of a single screening or re-screening attempt."""

    screen_date: date
    passed: bool
    failure_reasons: List[str] = field(default_factory=list)
    lab_failure_only: bool = False
    is_rescreen: bool = False


@dataclass
class Subject:
    """Trial subject tracking screening, consent, randomisation, visits, and status."""

    subject_id: str
    site_id: str
    sex: str
    age: int
    bmi: float
    consent_date: date
    distance_km: float = 0.0
    lab_values: Dict[str, float] = field(default_factory=dict)
    conditions: List[str] = field(default_factory=list)
    last_other_trial_date: Optional[date] = None
    status: SubjectStatus = SubjectStatus.SCREENING
    subject_number: Optional[str] = None
    stratum: Optional[str] = None
    arm: Optional[str] = None
    randomisation_date: Optional[date] = None
    withdrawal_date: Optional[date] = None
    withdrawal_reason: Optional[str] = None
    rescreen_count: int = 0
    screenings: List[ScreeningRecord] = field(default_factory=list)
    visits: List[Visit] = field(default_factory=list)
    deviations: List[Deviation] = field(default_factory=list)
    pi_ack_required: bool = False
    pi_ack_due_date: Optional[date] = None
    pi_acknowledged: bool = False


@dataclass
class Visit:
    """Planned or completed subject visit anchored to Day 0."""

    visit_code: str
    subject_id: str
    site_id: str
    day_offset: int
    target_date: date
    window_start: date
    window_end: date
    subject_reimbursement: float
    site_fee: float
    is_eos: bool = False
    status: VisitStatus = VisitStatus.SCHEDULED
    actual_date: Optional[date] = None
    sdv_verified: bool = False
    has_major_deviation: bool = False
    subject_paid_cycle: Optional[str] = None
    site_paid_cycle: Optional[str] = None


@dataclass
class Deviation:
    """Protocol deviation recorded for a subject/visit."""

    deviation_id: str
    subject_id: str
    site_id: str
    deviation_date: date
    severity: DeviationSeverity
    description: str
    visit_code: Optional[str] = None
    pi_acknowledged_date: Optional[date] = None


@dataclass
class Withdrawal:
    """Subject withdrawal record."""

    subject_id: str
    site_id: str
    withdrawal_date: date
    reason: str
    et_visit_due_date: date


@dataclass
class Query:
    """Data management query affecting site payment ageing and withholding."""

    query_id: str
    site_id: str
    subject_id: str
    opened_date: date
    status: QueryStatus = QueryStatus.OPEN
    resolved_date: Optional[date] = None
    deduction_applied_cycle: Optional[str] = None


@dataclass
class SubjectPaymentLine:
    """Calculated reimbursement line for a subject in a monthly cycle."""

    cycle: str
    subject_id: str
    site_id: str
    visit_code: str
    visit_date: date
    visit_amount: float
    travel_amount: float
    total_amount: float
    fy_cumulative: float
    fy_threshold_flagged: bool


@dataclass
class SitePaymentStatement:
    """Monthly site payment statement with holdbacks, deductions, and TDS."""

    cycle: str
    site_id: str
    gross_visit_fees: float
    screening_fees: float
    gross_total: float
    holdback_amount: float
    query_deductions: float
    net_before_tds: float
    tds_amount: float
    net_payable: float
    withheld: bool
    withhold_reason: Optional[str] = None
    paid_visit_keys: List[str] = field(default_factory=list)
    rolled_forward_visit_keys: List[str] = field(default_factory=list)
