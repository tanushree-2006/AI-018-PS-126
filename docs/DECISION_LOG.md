# Decision Log (AI-018 – PS-126)

1. **Pure Python dataclasses over external ORMs**: Zero external runtime dependencies, clean type hints, easy viva explanation.
2. **Explicit `SiteStatus` and `SubjectStatus` enums**: Prevents invalid state strings and enforces valid transitions.
3. **Chronological event list (`events.json`)**: Guarantees deterministic replay and clean `BR-12` precedence enforcement.
4. **Other-trial 90-day exclusion (`<= 90` days)**: Treated 90 days inclusive as within 90 days of prior trial participation.
5. **Re-screening allowed only for `lab_failure_only`**: Any non-lab failure (age, BMI, exclusion condition, prior trial) permanently blocks re-screening.
6. **Inclusive 14-day consent window (`<= 14` days)**: Randomisation on day 14 succeeds; day 15 marks `CONSENT_EXPIRED` and frees the slot.
7. **Asymmetric EOS window (`-14/+21`)**: Configured per visit in `protocol.json` rather than hardcoded special-case logic.
8. **Out-of-order visit guard**: Rejects recording Visit `N` before Visit `N-1`'s `window_start` opens (`BR-05`).
9. **Missed-visit grace period (`window_end + 7` days)**: Visits not completed by `window_end + 7` transition to `MISSED`; 2 consecutive misses trigger `LOST_TO_FOLLOW_UP`.
10. **Withdrawn subjects retain slot**: `site.enrolled_count` is not decremented on withdrawal (`BR-07`), unlike `SCREEN_FAILED` and `CONSENT_EXPIRED`.
11. **ET visit reimbursement**: Uses the next scheduled visit's reimbursement amount (`BR-08`) captured before cancelling future visits.
12. **Query deduction idempotency**: `deduction_applied_cycle` ensures an overdue query (`> 15` days) is deducted ₹500 once rather than repeatedly across monthly cycles.
13. **Query withholding hysteresis**: Withholds at `>= 20` open queries and only releases when `< 10` open queries (`BR-10`).
14. **Indian Financial Year (`Apr 1 – Mar 31`)**: Used for the ₹50,000 subject reimbursement tax/reporting flag (`BR-11`).
15. **Dedicated `queries.py` module**: Isolated query ageing and withholding logic from `payments.py` to keep financial calculations modular and independently testable.
