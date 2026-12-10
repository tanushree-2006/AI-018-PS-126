from src.loaders import (load_protocol, load_randomisation_sequences, load_sites,
                         load_subjects, load_visits)


def data_folder():
    return "data"


def test_load_protocol():
    protocol = load_protocol(data_folder())
    assert protocol["trial_id"] == "AI-018-PS-126"
    assert protocol["trial_enrolment_cap"] == 240


def test_load_sites():
    assert len(load_sites(data_folder())) == 3


def test_load_subjects_and_visits():
    assert len(load_subjects(data_folder())) == 4
    visits = load_visits(data_folder())
    assert len(visits) == 4
    assert visits[2].actual_date is None


def test_load_sequences():
    sequences = load_randomisation_sequences(data_folder())
    assert sequences["F-UNDER-45"] == ["A", "B", "A", "B"]
