from src.deviations import (add_deviation, needs_pi_acknowledgement,
                            site_needs_audit)


def test_minor_and_major_deviation_thresholds():
    deviations = {}
    for _ in range(4):
        deviations = add_deviation(deviations, "MINOR")
    assert needs_pi_acknowledgement(deviations["MINOR"], 0) is True
    assert needs_pi_acknowledgement(3, 2) is True
    assert needs_pi_acknowledgement(3, 1) is False


def test_site_audit():
    assert site_needs_audit(2, 10) is True
    assert site_needs_audit(1, 10) is False
    assert site_needs_audit(0, 0) is False
