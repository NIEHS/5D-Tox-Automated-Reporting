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
