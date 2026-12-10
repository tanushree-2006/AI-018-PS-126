"""Plain-English summary reports."""


def trial_summary(sites: list, subjects: list, visits: list) -> dict:
    """Build counts for a simple console report."""
    randomised = sum(1 for subject in subjects
                     if subject.randomisation_status == "RANDOMISED")
    completed = sum(1 for visit in visits
                    if visit.visit_status in ("IN_WINDOW", "OUT_OF_WINDOW"))
    return {
        "site_count": len(sites),
        "subject_count": len(subjects),
        "randomised_count": randomised,
        "completed_visit_count": completed,
    }
