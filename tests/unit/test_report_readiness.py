"""Whether a report is a draft: one rule for the preview and the hand-out
(ui_api.report_readiness)."""

from ui_api.report_readiness import BLOCKED, FINAL, NOT_FULLY_CHECKED, draft_status, whole_report

ITEM = {"id": "section", "level": "block", "section": "summary", "reason": "stale"}


def _own(items, complete=True):
    return {"ready": not items, "complete": complete, "checks": [{"id": "sections"}],
            "items": list(items)}


def _member(sid, items):
    return {"id": sid, "readiness": {"publish": _own(items)}}


def test_a_studys_items_are_listed_beside_the_reports_each_naming_its_study():
    got = whole_report(_own([]), [_member("X_rat", [ITEM]), _member("X_mouse", [])])
    assert got["items"] == [{**ITEM, "study": "X_rat"}]
    assert got["ready"] is False and got["checks"] == [{"id": "sections"}]


def test_an_item_the_report_already_lists_for_a_study_is_not_listed_twice():
    folded = {**ITEM, "study": "X_rat"}
    got = whole_report(_own([folded]), [_member("X_rat", [ITEM])])
    assert got["items"] == [folded]
    assert draft_status(got)["blocks"] == 1


def test_a_study_that_is_a_report_by_itself_has_only_its_own():
    assert whole_report(_own([ITEM]), None)["items"] == [ITEM]
    assert whole_report(None, None) == {"ready": True, "complete": False, "checks": [], "items": []}


def test_the_rule_blocked_then_not_fully_checked_then_final():
    assert draft_status(_own([ITEM, ITEM])) == {"status": BLOCKED, "is_draft": True, "blocks": 2}
    assert draft_status(_own([], complete=False)) == {
        "status": NOT_FULLY_CHECKED, "is_draft": True, "blocks": 0}
    assert draft_status(_own([])) == {"status": FINAL, "is_draft": False, "blocks": 0}


def test_the_preview_and_the_hand_out_say_the_same_of_the_same_report(monkeypatch):
    from ui_api import handoff, preview

    for readiness in (_own([ITEM]), _own([], complete=False), _own([])):
        monkeypatch.setattr(preview, "_readiness", lambda report, r=readiness: r)
        label = preview._label("report", "X")
        draft = handoff._draft(readiness)
        assert (label["status"] == "draft") == draft["is_draft"]
        assert draft["blocks"] == draft_status(readiness)["blocks"]
