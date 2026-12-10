"""
A report's document definition is an era base plus alterations (ADR-0029):
document_model.document_definition composes `extends` + `changes` on the raw
template entries, and the template loaders read the composed result.
"""

import textwrap

import pytest

from document_model import document_template as dt
from document_model.document_definition import load_definition


BASE = """
document:
- region: front
  children:
  - {id: foreword, type: front-matter, title: Foreword, data_key: foreword}
- region: body
  children:
  - id: methods
    type: heading-only
    title: Methods
    children:
    - {id: m-a, type: narrative, title: A, data_key: a, narrative_key: a}
    - {id: m-b, type: narrative, title: B, data_key: b}
book_meta:
  series: {title: Old Series, issn: 1111-1111}
  publisher: {name: Pub}
"""


@pytest.fixture()
def templates(tmp_path, monkeypatch):
    import document_model.document_config  # noqa: F401 — builds the shared tree first
    monkeypatch.setattr(dt, "TEMPLATES_DIR", tmp_path)

    def write(name: str, text: str) -> None:
        path = tmp_path / f"{name}.yaml"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(textwrap.dedent(text), encoding="utf-8")
    write("base", BASE)
    return write


def _ids(entries) -> list[str]:
    out = []
    for e in entries:
        if "id" in e:
            out.append(e["id"])
        out += _ids(e.get("children") or [])
    return out


def test_a_full_template_is_its_own_definition(templates):
    assert _ids(load_definition("base")["document"]) == ["foreword", "methods", "m-a", "m-b"]
    assert dt.load_packaging("base") == "chunked"


def test_changes_alter_the_base_in_order(templates):
    templates("eras/e1", """
        extends: base
        packaging: single-file
        book_meta: {series: {title: New Series}}
        changes:
          - set: methods
            element: sec
          - set: m-a
            title: A prime
            narrative_key: null
          - remove: foreword
          - insert: [{id: m-c, type: narrative, title: C, data_key: c}]
            after: m-a
          - move: m-b
            into: methods
            at: first
          - insert: [{id: disc, type: narrative, title: Discussion, data_key: d,
                      element: sec}]
            into: body
    """)
    doc = dt.load_template("eras/e1")
    assert _ids(doc) == ["methods", "m-b", "m-a", "m-c", "disc"]
    m_a = doc[1]["children"][0]["children"][1]
    assert m_a["title"] == "A prime" and "narrative_key" not in m_a
    assert dt.load_book_meta("eras/e1") == {"series": {"title": "New Series", "issn": "1111-1111"},
                                            "publisher": {"name": "Pub"}}
    assert dt.load_packaging("eras/e1") == "single-file"
    dt.instantiate(doc)                       # the composed document validates


def test_a_study_extends_an_era_that_extends_a_base(templates):
    templates("eras/e1", "extends: base\nchanges:\n  - remove: m-b\n")
    templates("studies/DTXSID0000001/document", "extends: eras/e1\nchanges:\n  - remove: m-a\n")
    assert _ids(dt.load_template("studies/DTXSID0000001/document")) == ["foreword", "methods"]
    from document_model.document_definition import study_definition_name
    assert study_definition_name("DTXSID0000001") == "studies/DTXSID0000001/document"
    assert study_definition_name("DTXSID0000002") is None


@pytest.mark.parametrize("text, message", [
    ("extends: base\nchanges:\n  - remove: nope\n", "no node 'nope'"),
    ("extends: base\nchanges:\n  - set: m-a\n    id: x\n", "not its id"),
    ("extends: base\nchanges:\n  - insert: [{id: x}]\n", "exactly one of"),
    ("extends: base\npackaging: zip\n", "packaging"),
    ("extends: base\ndocument: []\n", "unknown key"),
    # A single-file book's chapters are <sec>s, not <book-part>s.
    ("extends: base\npackaging: single-file\nchanges:\n  - set: foreword\n"
     "    book_part_type: ''\n", "'methods' is a <book-part>"),
    # …and no part type its template has no heading style for.
    ("extends: base\npackaging: single-file\n", "no NTP template heading makes"),
])
def test_bad_changes_fail_loudly(templates, text, message):
    templates("bad", text)
    with pytest.raises(ValueError, match=message):
        dt.load_template("bad")


def test_an_extends_cycle_fails(templates):
    templates("x", "extends: y\n")
    templates("y", "extends: x\n")
    with pytest.raises(ValueError, match="cycle"):
        dt.load_template("x")


def test_a_study_renders_from_its_own_definition(templates):
    """With no session view or session document, a study's tree, series facts,
    packaging and object placement come from templates/studies/<DTXSID>/."""
    from document_model.view_config import build_view_tree, study_document_facts

    templates("studies/DTXSID0000001/document", """
        extends: base
        packaging: single-file
        object_position: {back: float}
        changes:
          - remove: foreword
          - set: methods
            element: sec
    """)
    tree = build_view_tree("DTXSID0000001", "default")
    assert [n.id for n in tree] == ["methods"]
    facts = study_document_facts("DTXSID0000001")
    assert facts["packaging"] == "single-file"
    assert facts["object_position"] == {"back": "float"}
    assert facts["book_meta"]["series"]["title"] == "Old Series"


def test_find_node_resolves_in_the_tree_being_rendered():
    from document_model.document_node import DocNode
    from document_model.document_tree import find_node, rendering_tree

    mine = [DocNode(id="background", title="Mine", node_type="narrative", level=1)]
    assert find_node("background").title != "Mine"
    with rendering_tree(mine):
        assert find_node("background").title == "Mine"
    assert find_node("background").title != "Mine"


def test_an_empty_part_type_means_none(templates):
    """`book_part_type: ""` gives a part no type; absent, the element's default."""
    templates("e", """
        extends: base
        packaging: single-file
        changes:
          - set: foreword
            book_part_type: ""
          - set: methods
            element: sec
    """)
    nodes = {n.id: n for n in dt.instantiate(dt.load_template("e"))}
    assert nodes["foreword"].book_part_type is None
    assert nodes["methods"].element == "sec" and nodes["methods"].book_part_type is None


def test_a_title_names_the_study_chemical():
    """`${chemical_name}` in a title is the study's (study_tree, every surface);
    the shared tree keeps the placeholder, and a study without the fact keeps it
    as written."""
    from document_model.document_node import DocNode
    from document_model.document_tree import study_tree

    base = [DocNode(id="a", node_type="heading-only", title="Quantitation of ${chemical_name} in Plasma")]
    ours = study_tree(base, None, None, {"chemical_name": "PFHxSAm"})
    assert ours[0].title == "Quantitation of PFHxSAm in Plasma"
    assert base[0].title == "Quantitation of ${chemical_name} in Plasma"
    assert study_tree(base, None, None, {})[0].title == base[0].title


def test_a_study_without_a_definition_is_written_to_the_latest_generation():
    from document_model.document_definition import DEFAULT_DEFINITION, definition_name
    assert DEFAULT_DEFINITION == "eras/niehs-proposed"
    assert definition_name("DTXSID0000002") == DEFAULT_DEFINITION


def test_the_2026_books_word_the_foreword_their_own_way():
    """NIEHS-12, 13 reword the Foreword (no "began in 2022", "This report is
    available … on the NIEHS website"); the shared template keeps the
    2022–2023 books' text.  Links stay links."""
    from document_model.document_template import load_foreword
    new = load_foreword("eras/niehs-2026")
    old = load_foreword("niehs-5day-report")
    assert len(new) == len(old) == 3
    assert new[2][0] == "This report is available free of charge on the "
    assert new[2][1] == {"type": "ext-link", "text": "NIEHS website",
                         "href": "https://www.niehs.nih.gov/research/atniehs/dtt/assoc/reports"}
    assert not any("began in 2022" in r for p in new for r in p if isinstance(r, str))
    assert old[1][0].startswith("The NIEHS Report series began in 2022.")
    assert load_foreword("eras/niehs-2023") == old


# ---------------------------------------------------------------------------
# A definition is parsed once while its files are unchanged
# ---------------------------------------------------------------------------

@pytest.fixture()
def parses(templates, tmp_path, monkeypatch):
    """A study's definition extending the base, written a while ago, and the
    names of the files parsed (a counting stand-in around the YAML parser)."""
    import os

    import yaml
    from document_model import document_definition as dd

    templates("study", """
        extends: base
        changes:
        - set: m-a
          title: A of the study
    """)

    def settle():
        for path in tmp_path.glob("*.yaml"):
            os.utime(path, ns=(10**18, 10**18))
    settle()
    parsed, real = [], yaml.safe_load

    def safe_load(text):
        parsed.append(1)
        return real(text)
    monkeypatch.setattr(dd.yaml, "safe_load", safe_load)
    return parsed, settle


def _title(raw, node_id):
    def find(entries):
        for e in entries:
            if e.get("id") == node_id:
                return e
            found = find(e.get("children") or [])
            if found:
                return found
    return find(raw["document"])["title"]


def test_a_definition_is_parsed_once_while_its_files_are_unchanged(parses):
    parsed, _settle = parses
    first = dt.load_raw("study")
    assert _title(first, "m-a") == "A of the study" and len(parsed) == 2    # study + base
    # Every loader of the template reads the same definition: no file is parsed again.
    assert dt.load_raw("study") == first == load_definition("study")
    assert dt.load_book_meta("study")["series"]["title"] == "Old Series"
    assert len(parsed) == 2


def test_each_caller_has_its_own_copy_of_the_definition(parses):
    first = load_definition("study")
    first["document"].clear()
    first["book_meta"]["series"]["title"] = "altered by a caller"
    again = load_definition("study")
    assert _title(again, "m-a") == "A of the study"
    assert again["book_meta"]["series"]["title"] == "Old Series"


def test_a_changed_file_of_the_chain_is_read_again(parses, templates, tmp_path):
    parsed, settle = parses
    load_definition("study")
    # The base it extends changes (same length, so only its time tells).
    templates("base", BASE.replace("title: B,", "title: Z,"))
    settle()
    import os
    os.utime(tmp_path / "base.yaml", ns=(10**18 + 1, 10**18 + 1))
    assert _title(load_definition("study"), "m-b") == "Z"
    # A file just written is read at every call: it can be written again
    # within the grain of the file system's clock.
    templates("study", """
        extends: base
        changes:
        - set: m-a
          title: Another title
    """)
    count = len(parsed)
    assert _title(load_definition("study"), "m-a") == "Another title"
    assert _title(load_definition("study"), "m-a") == "Another title"
    assert len(parsed) == count + 4
    # A file of the chain that is gone is an error again, not a kept answer.
    settle()
    load_definition("study")
    (tmp_path / "base.yaml").unlink()
    with pytest.raises(FileNotFoundError):
        load_definition("study")


def test_every_format_states_its_own_names_and_they_are_not_inherited():
    from document_model.document_definition import (
        NAME_KINDS, era_title, load_definition, templates_dir,
    )
    eras = sorted(f"eras/{p.stem}" for p in (templates_dir() / "eras").glob("*.yaml"))
    assert eras
    for era in eras:
        names = era_title(era)
        assert set(names) == set(NAME_KINDS)
        assert all(v and v != era for v in names.values()), era
        # the names are the file's alone: composing a definition drops them
        assert "names" not in load_definition(era)
    assert era_title("eras/niehs-2026")["short"] == "NIEHS Report, 2026"
    # a format that states none is named by its file, never guessed
    assert era_title("eras/no-such-format") == dict.fromkeys(NAME_KINDS, "eras/no-such-format")
    assert era_title(None)["title"] == "an undeclared format"
