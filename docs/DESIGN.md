# Design Document & Business Rule Traceability (AI-018 – PS-126)

**Team:** AI-018 (`Sri Hari` – 2463060, `Tanushree R` – 2463062)  
**Problem Statement:** PS-126 – Clinical Trial Site Enrolment, Visit Window and Subject Payment Engine

---

## 1. Domain Glossary
- **Protocol**: Master configuration defining eligibility criteria, lab ranges, visit schedule, allocation blocks, and payment rules.
- **Site**: Clinical trial centre with an enrolment cap, activation date, IRB expiry date, and audit/hold status.
- **Subject**: Trial participant progressing from screening and consent through randomisation, follow-up visits, and completion/withdrawal.
- **Screening / Re-screening**: Eligibility check against age, BMI, labs, exclusions, and prior trial history. One re-screen is permitted after 30 days for lab-only failures.
- **Stratum**: Sub-group (`Sex × Age Band <45 / ≥45`) used to maintain balanced 1:1 block-4 randomisation.
- **Visit Window**: Allowed date interval around each Day 0-anchored target visit date (`IN_WINDOW`, `OUT_OF_WINDOW`, `MISSED`).
- **Deviation**: Protocol non-compliance classified as `MINOR` or `MAJOR`, governing PI acknowledgement and site audit/CAPA holds.
- **Holdback**: 10% retention on site payments held until closeout/release conditions are met.
- **IRB**: Institutional Review Board approval; expiry places a site `ON_HOLD` for new screening/randomisation.
- **SDV**: Source Data Verification; required before a completed visit is paid in a monthly cycle.

---

## 2. Class Diagram
```mermaid
classDiagram
    class Protocol {
        +string protocol_id
        +int trial_cap
        +dict lab_ranges
        +list~VisitDefinition~ visit_schedule
        +dict allocation_sequences
    }
    class Site {
        +string site_id
        +int enrolment_cap
        +date activation_date
        +date irb_expiry_date
        +SiteStatus status
        +int enrolled_count
    }
    class Subject {
        +string subject_id
        +string site_id
        +string sex
        +int age
        +float bmi
        +date consent_date
        +SubjectStatus status
        +string stratum
        +string arm
        +date randomisation_date
    }
    class Visit {
        +string visit_code
        +date target_date
        +date window_start
        +date window_end
        +date actual_date
        +VisitStatus status
        +bool sdv_verified
    }
    class Deviation {
        +string deviation_id
        +DeviationSeverity severity
        +date deviation_date
    }
    class Query {
        +string query_id
        +date opened_date
        +QueryStatus status
    }
    Site "1" --> "0..*" Subject : enrols
    Subject "1" --> "0..*" Visit : follows
    Subject "1" --> "0..*" Deviation : records
    Site "1" --> "0..*" Query : receives
```

---

## 3. Subject State Diagram
```mermaid
stateDiagram-v2
    [*] --> SCREENING
    SCREENING --> ELIGIBLE : Screening Passed
    SCREENING --> SCREEN_FAILED : Criteria Failed
    SCREEN_FAILED --> ELIGIBLE : 1 Lab-Only Re-screen >= 30d Passed
    ELIGIBLE --> CONSENT_EXPIRED : Randomisation > 14d post-consent
    CONSENT_EXPIRED --> ELIGIBLE : Re-consent
    ELIGIBLE --> RANDOMISED : Block-4 Stratum Allocation
    RANDOMISED --> COMPLETED : EOS Visit Completed
    RANDOMISED --> LOST_TO_FOLLOW_UP : 2 Consecutive Missed Visits
    RANDOMISED --> WITHDRAWN : Withdrawal + ET Visit
```

---

## 4. Business Rule Traceability Matrix

| Rule ID | Summary | Implementation | Test Coverage |
| :--- | :--- | :--- | :--- |
| **BR-01** | Age, BMI, labs, exclusions, 90d trial, 30d lab-only re-screen | `src/screening.py` | `test_br01_*` |
| **BR-02** | Site/trial caps, IRB expiry → `ON_HOLD` (follow-up continues) | `src/screening.py` | `test_br02_*` |
| **BR-03** | Block-4 1:1 strata, sequential subject IDs, 14d consent | `src/randomisation.py` | `test_br03_*` |
| **BR-04** | Day 0 schedule, windows, asymmetric `-14/+21` EOS | `src/visits.py` | `test_br04_*` |
| **BR-05** | `IN_WINDOW`/`OUT_OF_WINDOW`/`MISSED`, order guard, 2 misses → LTFU | `src/visits.py` | `test_br05_*` |
| **BR-06** | `>3` minor / `>1` major → 10d PI ack; `>10%` major → `FOR_AUDIT`/CAPA | `src/deviations.py` | `test_br06_*` |
| **BR-07** | Withdrawal retains data & slot; 14d ET visit | `src/withdrawals.py` | `test_br07_*` |
| **BR-08** | Visit bands + ₹10/km (max ₹800), ET next-visit amount | `src/payments.py` | `test_br08_*` |
| **BR-09** | Screening/visit fees, 80% OOW, 10% holdback, SF cap | `src/payments.py` | `test_br08_*`, `test_br09_*` |
| **BR-10** | 15d query SLA, ₹500 overdue deduction, ≥20 withhold / <10 release | `src/queries.py` | `test_br10_*`, `test_query_*` |
| **BR-11** | Monthly cycles, SDV roll-forward, 10% TDS, ₹50,000 FY flag | `src/payments.py` | `test_br11_*` |
| **BR-12** | Chronological event dispatch in strict rule precedence | `src/main.py` | `test_br12_*` |

---

## 5. Module Ownership (2-Member Split)
- **Sri Hari (2463060)**: `models.py`, `loaders.py`, `screening.py`, `randomisation.py`, `visits.py` (`BR-01`–`BR-05`)
- **Tanushree R (2463062)**: `deviations.py`, `withdrawals.py`, `queries.py`, `payments.py`, `reports.py`, `main.py` (`BR-06`–`BR-12`)
