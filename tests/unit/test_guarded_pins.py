"""The two pin acts a front end calls (safeguards.guarded): a person's choice
of the analysis method, and of how the study follows its report definition."""

import json

import pytest

from pipeline import method_profile as mp
from safeguards import guarded
from safeguards.refusals import StudyRefusal

ID = "DTXSID9000055"


@pytest.fixture
def study(sessions_dir):
    d = sessions_dir / ID
    d.mkdir(parents=True)
    return d


def test_a_named_method_fixes_the_study_on_it_as_a_persons_choice(study):
    pin = guarded.choose_method(ID, "ntp-5day-2021")
    assert (pin["name"], pin["mode"], pin["pinned_by"]) == ("ntp-5day-2021", mp.FIXED, "user")
    assert mp.chosen_by_person(mp.read_pin(ID))


def test_newest_follows_the_series(study):
    pin = guarded.choose_method(ID, mp.NEWEST)
    assert (pin["name"], pin["mode"]) == (mp.newest_profile(), mp.TRACK)
    assert mp.chosen_by_person(pin)


def test_a_method_that_does_not_exist_is_refused_and_pins_nothing(study):
    with pytest.raises(mp.MethodProfileError):
        guarded.choose_method(ID, "ntp-5day-1999")
    assert mp.read_pin(ID) is None


def test_a_report_over_several_studies_has_no_method_of_its_own(study):
    (study / "studies.json").write_text(json.dumps({"rat": ID + "_rat"}))
    with pytest.raises(StudyRefusal) as refused:
        guarded.choose_method(ID, "ntp-5day-2021")
    assert refused.value.code == "report_has_no_data" and mp.read_pin(ID) is None


def test_the_definition_is_fixed_or_followed_by_a_persons_choice(study):
    from document_model import definition_pin as dp
    pin = guarded.pin_definition(ID, dp.FIXED)
    assert (pin["mode"], pin["pinned_by"]) == (dp.FIXED, "user")
    assert guarded.pin_definition(ID, dp.TRACK)["mode"] == dp.TRACK
    with pytest.raises(dp.DefinitionPinError):
        guarded.pin_definition(ID, "sometimes")


def test_a_published_companions_definition_is_the_books(study):
    from rendering.published_clone import CLONE_FILE
    (study / CLONE_FILE).write_text("{}")
    with pytest.raises(StudyRefusal) as refused:
        guarded.pin_definition(ID, "fixed")
    assert refused.value.code == "read_only_session"
