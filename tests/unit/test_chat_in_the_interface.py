"""The chat as the interface's "Ask" panel uses it: a read creates nothing,
a question is kept with who asked it, and a study's data go only to a model
the study may use."""

from __future__ import annotations

import json

import pytest

STUDY = "DTXSID0000888"


@pytest.fixture
def study(sessions_dir):
    folder = sessions_dir / STUDY
    folder.mkdir()
    (folder / "identity.json").write_text(json.dumps({"name": "Testane"}))
    return folder


def test_reading_the_conversations_of_a_study_creates_nothing(study):
    from pipeline import chat_store

    assert chat_store.list_threads(STUDY) == []
    assert chat_store.load_thread(STUDY, "t1700000000-abcdef") is None
    assert not (study / "chat").exists()


def test_a_conversation_is_kept_once_it_is_made(study):
    from pipeline import chat_store

    thread = chat_store.new_thread(STUDY)
    assert (study / "chat" / f"{thread['id']}.json").is_file()
    assert [t["id"] for t in chat_store.list_threads(STUDY)] == [thread["id"]]


def test_a_question_is_kept_with_who_asked_it(study):
    from pipeline import chat_store

    thread = chat_store.new_thread(STUDY)
    chat_store.append_turn(thread, "Which organ weights changed?",
                           {"answer": "Liver [S1].", "references": [], "model_used": "m"},
                           [], asked_by="A. Person")
    asked, answered = thread["messages"]
    assert asked["by"] == "A. Person" and asked["content"] == "Which organ weights changed?"
    assert "by" not in answered
    # nobody named: no name is made up
    chat_store.append_turn(thread, "And the kidney?", {"answer": "Yes."}, [])
    assert "by" not in thread["messages"][2]


def test_a_question_is_refused_for_a_model_the_study_may_not_use(study):
    from fastapi.testclient import TestClient

    from pipeline import chat_store
    from web_routes.background_server import app

    thread = chat_store.new_thread(STUDY)
    answer = TestClient(app).post(
        f"/api/chat/{STUDY}/threads/{thread['id']}/messages",
        json={"message": "What changed?", "model": "some-public-model"})
    assert answer.status_code == 403
    assert "may only go to models" in answer.json()["error"]
    # nothing was asked and nothing was kept
    assert chat_store.load_thread(STUDY, thread["id"])["messages"] == []


def test_the_chat_is_told_the_methods_cutoffs_and_to_answer_both_ways():
    """The maintainer, 2026-12-15: the study's database holds every gene set,
    the report only those the method keeps; the chat gives both answers."""
    from narrative.chat_agent import SYSTEM_PROMPT, gene_sets_note

    note = gene_sets_note({"pct": 5, "min_genes": 20, "max_genes": 500, "min_bmd": 3})
    assert "n_genes BETWEEN 20 AND 500 AND n_genes_with_bmd >= 3" in note
    assert "100.0 * n_genes_with_bmd / n_genes >= 5" in note
    assert "give BOTH answers" in note
    assert "as the report prints it" in note and "among all gene sets in the data" in note
    # a study whose method cannot be read: the chat says which answer it gives
    assert "could not be read" in gene_sets_note(None)
    assert "could not be read" in gene_sets_note({"pct": 5})
    system = SYSTEM_PROMPT.format(chemical="Testane", gene_sets=note)
    assert "Testane" in system and "unit of this study's doses was not stated" in system
    # the statistic the report ranks by, and the study's unit: each was got
    # wrong in a real answer (a ranking by the median; "mg/kg" for ppm)
    full = gene_sets_note({"pct": 5, "min_genes": 20, "max_genes": 500, "min_bmd": 3},
                          ["fifth_pct", "median"], "ppm")
    assert "ranks gene sets by stat = 'fifth_pct' (it also reports median)" in full
    assert "are in ppm. State that unit with every such number, and no other." in full


def test_a_turn_carries_the_cutoffs_to_the_model():
    import asyncio

    from narrative.chat_agent import run_turn
    from narrative.chat_tools import ChatToolbox, SourceRegistry

    seen = {}

    class Messages:
        async def create(self, **kwargs):
            seen.update(kwargs)

            class Response:
                stop_reason = "end_turn"
                content = [type("Block", (), {"type": "text", "text": "Both answers."})()]
            return Response()

    client = type("Client", (), {"messages": Messages()})()
    toolbox = ChatToolbox("DTXSID0000888", SourceRegistry.from_json(None),
                          chemical_name="Testane", casrn="")
    out = asyncio.run(run_turn(
        history=[], user_message="Which lung gene set is most sensitive?", toolbox=toolbox,
        chemical_name="Testane", client=client,
        gene_set_cutoffs={"pct": 5, "min_genes": 20, "max_genes": 500, "min_bmd": 3}))
    assert out["answer"] == "Both answers."
    assert "n_genes_with_bmd >= 3" in seen["system"] and "give BOTH answers" in seen["system"]
