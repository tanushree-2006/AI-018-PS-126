
"""Track minor and major clinical trial deviations."""

from datetime import date


def add_deviation(subject_deviations: dict, deviation_type: str) -> dict:
    if deviation_type not in ("MINOR", "MAJOR"):
        raise ValueError("deviation_type must be MINOR or MAJOR")

    subject_deviations[deviation_type] = (
        subject_deviations.get(deviation_type, 0) + 1
    )

    return subject_deviations


def record_deviation(deviations: list, subject_id: str,
                     deviation_type: str, description: str,
                     deviation_date: date) -> dict:
    """Create a detailed deviation record."""

    if deviation_type not in ("MINOR", "MAJOR"):
        raise ValueError("Invalid deviation type")

    if not description.strip():
        raise ValueError("Description cannot be empty")

    deviation = {
        "deviation_id": f"DEV-{len(deviations) + 1:03d}",
        "subject_id": subject_id,
        "deviation_type": deviation_type,
        "description": description.strip(),
        "deviation_date": deviation_date,
        "status": "OPEN",
        "corrective_action": None
    }

    deviations.append(deviation)

    return deviation


def resolve_deviation(deviation: dict, corrective_action: str) -> bool:
    """Resolve a deviation with a recorded corrective action."""

    if not corrective_action.strip():
        return False

    deviation["corrective_action"] = corrective_action.strip()
    deviation["status"] = "RESOLVED"

    return True


def needs_pi_acknowledgement(minor_count: int, major_count: int) -> bool:
    return minor_count > 3 or major_count > 1


def site_needs_audit(major_deviations: int, total_visits: int) -> bool:
    if total_visits == 0:
        return False

    return (major_deviations / total_visits) > 0.10
