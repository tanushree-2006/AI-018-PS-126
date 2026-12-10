
"""Main demonstration entry point.

Run with: python3 -m src.main
"""

from datetime import date
from pathlib import Path

from .loaders import (
    load_protocol,
    load_randomisation_sequences,
    load_sites,
    load_subjects,
    load_visits,
    load_randomisation_sequences
)
from .reports import trial_summary
from .screening import (
    check_site_status,
    check_enrolment_limits,
    screen_participant
)
from .randomisation import randomise_subject
from .payments import monthly_verified_total


def main() -> None:
    base = Path(__file__).resolve().parent.parent
    data_folder = base / "data"

    protocol = load_protocol(data_folder)
    sites = load_sites(data_folder)
    subjects = load_subjects(data_folder)
    visits = load_visits(data_folder)
    sequences = load_randomisation_sequences(data_folder)

    # Use one consistent date for this fictional demonstration.
    demo_date = date(2026, 1, 15)

    print("Clinical Trial Engine -", protocol["trial_id"])
    print("Loaded sites:", len(sites))
    print("Loaded subjects:", len(subjects))

    site_lookup = {}

    for site in sites:
        status = check_site_status(site, demo_date)
        site_lookup[site.site_id] = site
        print(site.site_id, "status:", status)

    sequence_index = {}
    site_counts = {}
    randomised_count = 0

    for subject in subjects:
        screening = screen_participant(subject, protocol)

        print(
            subject.subject_id,
            "screening:", screening["result"],
            "failures:", ", ".join(screening["failures"]) or "none"
        )

        if screening["result"] != "PASS":
            continue

        site = site_lookup[subject.site_id]

        # Prevent enrolment at sites with expired IRB approval.
        if site.status == "ON_HOLD":
            print(subject.subject_id, "randomisation: SITE_ON_HOLD")
            continue

        # Check trial-wide and site-specific enrolment caps.
        allowed, limit_status = check_enrolment_limits(
            subject,
            site,
            randomised_count,
            site_counts.get(subject.site_id, 0),
            protocol["trial_enrolment_cap"]
        )

        if not allowed:
            print(subject.subject_id, "randomisation:", limit_status)
            continue

        allocation, status = randomise_subject(
            subject,
            sequences,
            sequence_index,
            demo_date,
            randomised_count,
            site_counts
        )

        if allocation is not None:
            randomised_count += 1
            print(subject.subject_id, "randomisation:", allocation)
        else:
            print(subject.subject_id, "randomisation:", status)

    print("Summary:", trial_summary(sites, subjects, visits))
    print(
        "January verified subject payment:",
        monthly_verified_total(visits, 1, 2026, protocol)
    )


if __name__ == "__main__":
    main()
