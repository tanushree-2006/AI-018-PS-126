# AI-018 – PS-126: Clinical Trial Site Enrolment, Visit Window & Subject Payment Engine

**Team:** AI-018 (`Sri Hari`, `Tanushree R`)  
**Language:** Python 3.10+

## Project Structure
```text
AI-018-PS-126/
├── data/               # Sample protocol.json, sites.csv, subjects.csv, events.json
├── docs/               # Design document and decision log
├── src/
│   ├── models.py       # Domain dataclasses, enums, and exceptions
│   ├── loaders.py      # JSON/CSV loaders with schema validation
│   ├── screening.py    # BR-01 & BR-02: Eligibility, re-screening, IRB/caps
│   ├── randomisation.py# BR-02 & BR-03: Stratified block-4 randomisation & consent
│   ├── visits.py       # BR-04 & BR-05: Day 0 calendar, windows, LTFU
│   ├── deviations.py   # BR-06: PI ack & site FOR_AUDIT / CAPA
│   ├── withdrawals.py  # BR-07: Early termination & slot retention
│   ├── payments.py     # BR-08..BR-11: Reimbursements, site fees, queries, TDS
│   ├── reports.py      # CSV report exporters
│   └── main.py         # BR-12 TrialEngine orchestrator & CLI
└── tests/              # pytest suite mapped to BR-01..BR-12
```

## Setup & Run
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### Run CLI Demo
```bash
python -m src.main --protocol data/protocol.json --sites data/sites.csv --subjects data/subjects.csv --events data/events.json --out outputs
```

### Run Test Suite
```bash
pytest -v
```
