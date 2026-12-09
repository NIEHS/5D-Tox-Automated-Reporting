"""The words the interface's backend serves follow the wording rule of every
text the study team reads: nobody is addressed directly."""

import importlib
import pkgutil
import re

import ui_api
from safeguards.refusals import REFUSALS

SECOND_PERSON = re.compile(r"\b(you|your|yours|yourself)\b", re.IGNORECASE)


def test_no_refusal_of_the_interface_addresses_its_reader():
    # every module of the interface registers its refusals when it is imported
    for module in pkgutil.iter_modules(ui_api.__path__):
        importlib.import_module(f"ui_api.{module.name}")
    addressed = {code: refusal.say for code, refusal in REFUSALS.items()
                 if SECOND_PERSON.search(refusal.say)}
    assert addressed == {}
