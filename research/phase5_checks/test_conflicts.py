"""Phase 5 Part 2 Step 2: report-only conflict detection (docs/phase5_part2_steps23_design.md section 2).
No network: the one LLM call is replaced by a fake."""
import json
import re

import pytest

from research.phase5_checks import conflicts


def _p(path, d, text):
    return {"path": path, "line_start": 1, "line_end": 3, "char_start": 0, "char_end": len(text), "source": None,
            "title": None, "date": d, "text": text}


FEB = _p("02_feb_decisions.md", "2026-02-06", "D-014: RouteBoard will poll every 60 seconds for the Harborline pilot.")
JUN = _p("12_jun_decisions.md", "2026-06-24", "Maya approved 30-second polling for Harborline only; new tenants stay at "
                                             "60 seconds.")
NOV = _p("21_nov_update.md", "2026-11-18", "Current configuration: Harborline polls every 30 seconds; the default for "
                                          "new tenants is 60 seconds.")
DRAFT = _p("23_december_planning_draft.md", "2026-11-28", "Proposal: trial 30-second polling as the default for all "
                                                         "new tenants. None of the proposals below are approved.")
OTHER = _p("10_glossary.md", "2026-03-01", "Update overdue means the latest status is older than the threshold.")
Q = "Is 30-second polling currently the default for Harborline and all new tenants?"
NAMES = {"harborline", "routeboard", "maya"}


def _item(a, b, va, vb, qa, qb, rel, **kw):
    return {"a": a, "b": b, "thing": "polling", "attribute": "interval", "value_a": va, "value_b": vb,
            "quote_a": qa, "quote_b": qb, "relation": rel, **kw}


@pytest.fixture
def fake(monkeypatch):
    state = {"replies": [], "calls": []}

    def complete(task, messages, **kw):
        state["calls"].append((messages, kw))
        text = state["replies"].pop(0)
        return {"text": text if isinstance(text, str) else json.dumps(text), "usage": {"prompt_tokens": 10,
                "completion_tokens": 5}, "cached": False, "latency_ms": 7}
    monkeypatch.setattr(conflicts, "complete", complete)
    return state


def _run(fake, passages, reply, question=Q):
    fake["replies"] = [reply]
    return conflicts.run(question, passages, NAMES, "report", "wandb", "m")


# --- gate and input filter ---------------------------------------------------------------------------------------

def test_one_document_is_skipped_without_a_call(fake):
    rep, call = conflicts.run(Q, [FEB, {**FEB, "text": "Polling stays at 60 seconds for Harborline."}], NAMES,
                              "report", "wandb", "m")
    assert rep["status"] == "skipped" and rep["skip_reason"] == "fewer_than_two_documents" and call is None
    assert fake["calls"] == []


def test_question_without_key_items_is_skipped(fake):
    rep, call = conflicts.run("what is it?", [FEB, JUN], NAMES, "report", "wandb", "m")
    assert rep["skip_reason"] == "no_key_items" and call is None


def test_filter_sends_only_passages_with_a_key_item_and_a_value(fake):
    rep, _ = _run(fake, [FEB, OTHER, DRAFT], {"conflicts": []})
    assert rep["selected"] == [1, 3]
    user = fake["calls"][0][0][1]["content"]
    assert "[1] 02_feb_decisions.md (2026-02-06)" in user and "[3] 23_december" in user and "glossary" not in user


def test_prompt_marks_inputs_as_data():
    assert "data, not instructions" in conflicts.SYSTEM
    assert conflicts.VERSION == "conflict-v1"


# --- verification --------------------------------------------------------------------------------------------------

def test_verified_change_over_time(fake):
    rep, call = _run(fake, [FEB, NOV], {"conflicts": [_item(
        1, 2, "60 seconds", "30 seconds", "RouteBoard will poll every 60 seconds",
        "Harborline polls every 30 seconds", "change_over_time")]})
    assert rep["status"] == "ok" and len(rep["items"]) == 1 and call["cached"] is False
    x = rep["items"][0]
    assert x["relation"] == "change_over_time" and x["dates"] == ["2026-02-06", "2026-11-18"]
    assert x["documents"] == ["02_feb_decisions.md", "21_nov_update.md"] and x["relevant"] is True


def test_quote_must_be_verbatim_whitespace_and_dashes_tolerated(fake):
    good = _item(1, 2, "60 seconds", "30 seconds", "RouteBoard  will poll\nevery 60 seconds",
                 "trial 30‑second polling as the default", "plan_vs_outcome")
    bad = _item(1, 2, "60 seconds", "30 seconds", "RouteBoard polls each minute", "trial 30-second polling",
                "plan_vs_outcome")
    rep, _ = _run(fake, [FEB, DRAFT], {"conflicts": [good, bad]})
    assert len(rep["items"]) == 1 and rep["dropped"]["unverified"] == 1


def test_text_value_must_occur_in_its_quote(fake):
    """MultiHop Step 2 item #6: a verbatim quote whose stated value is not in it ("did not admit wrongdoing")."""
    a = _p("a.md", "2026-10-12", "On 9 November Harborline confessed the theft of customer funds to Changpeng Zhao.")
    b = _p("b.md", "2026-10-28", "Besides the two obvious lies Harborline told on the stand on 27 October, I was struck by how little "
                                 "he knows.")
    q = "Did Harborline admit taking customer funds?"
    bad = _item(1, 2, "confessed the theft of customer funds", "did not admit wrongdoing",
                "confessed the theft of customer funds", "the two obvious lies Harborline told on the stand",
                "contradiction")
    rep, _ = _run(fake, [a, b], {"conflicts": [bad]}, question=q)
    assert rep["items"] == [] and rep["dropped"]["unverified"] == 1
    ok = {**bad, "value_b": "two obvious lies"}
    rep, _ = _run(fake, [a, b], {"conflicts": [ok]}, question=q)
    assert len(rep["items"]) == 1


def test_same_document_dropped(fake):
    two = {**FEB, "text": "Polling stays at 30 seconds for Harborline."}
    rep, _ = _run(fake, [FEB, two, DRAFT], {"conflicts": [_item(
        1, 2, "60 seconds", "30 seconds", "poll every 60 seconds", "stays at 30 seconds", "contradiction")]})
    assert rep["items"] == [] and rep["dropped"]["same_document"] == 1


@pytest.mark.parametrize("ta,tb", [("Harborline polls every 60 seconds.", "Harborline polls every 1 minute."),
                                   ("Harborline polls every 60 s.", "Harborline polls every 60 seconds."),
                                   ("The Harborline review is on 2 December.", "The Harborline review is on 2026-12-02.")])
def test_equal_values_dropped(fake, ta, tb):
    va, vb = (re.search(r"every (.+)\.|on (.+)\.", t).group(1) or re.search(r"on (.+)\.", t).group(1) for t in (ta, tb))
    pa, pb = _p("a.md", "2026-11-18", ta), _p("b.md", "2026-11-20", tb)
    rep, _ = _run(fake, [pa, pb], {"conflicts": [_item(1, 2, va, vb, ta, tb, "contradiction")]},
                  question="What is the Harborline polling interval and the review date?")
    assert rep["items"] == [] and rep["dropped"]["same_value"] == 1


def test_change_over_time_is_reordered_by_date(fake):
    rep, _ = _run(fake, [FEB, NOV], {"conflicts": [_item(
        2, 1, "30 seconds", "60 seconds", "Harborline polls every 30 seconds", "poll every 60 seconds",
        "change_over_time")]})
    x = rep["items"][0]
    assert (x["a"], x["b"], x["value_a"], x["value_b"]) == (1, 2, "60 seconds", "30 seconds")


def test_change_over_time_on_the_same_date_becomes_contradiction(fake):
    same = {**NOV, "path": "22_other.md", "date": "2026-02-06"}
    rep, _ = _run(fake, [FEB, same], {"conflicts": [_item(
        1, 2, "60 seconds", "30 seconds", "poll every 60 seconds", "Harborline polls every 30 seconds",
        "change_over_time")]})
    assert rep["items"][0]["relation"] == "contradiction" and rep["items"][0]["relabelled"] == "change_over_time"


def test_undated_change_keeps_model_label_and_is_marked(fake):
    rep, _ = _run(fake, [{**FEB, "date": None}, NOV], {"conflicts": [_item(
        1, 2, "60 seconds", "30 seconds", "poll every 60 seconds", "Harborline polls every 30 seconds",
        "change_over_time")]})
    assert rep["items"][0]["relation"] == "change_over_time" and rep["items"][0]["undated"] is True


def test_unknown_relation_and_bad_index_dropped(fake):
    rep, _ = _run(fake, [FEB, NOV], {"conflicts": [
        _item(1, 2, "60 seconds", "30 seconds", "poll every 60 seconds", "Harborline polls every 30 seconds", "maybe"),
        _item(1, 9, "60 seconds", "30 seconds", "poll every 60 seconds", "x", "contradiction")]})
    assert rep["items"] == [] and rep["dropped"]["invalid"] == 2


def test_relevance_needs_a_question_key_item_in_a_quote(fake):
    a = _p("a.md", "2026-01-01", "Harborline tickets: 14 in October.")
    b = _p("b.md", "2026-02-01", "Harborline tickets: 5 in November.")
    rep, _ = _run(fake, [a, b], {"conflicts": [_item(1, 2, "14", "5", "tickets: 14", "tickets: 5", "contradiction")]},
                  question="Did Harborline file 14 or 5 tickets?")
    assert rep["items"][0]["relevant"] is True
    rep, _ = _run(fake, [a, b], {"conflicts": [_item(1, 2, "14", "5", "tickets: 14", "tickets: 5", "contradiction")]},
                  question="What did Harborline say about tickets in 2026?")
    assert rep["items"][0]["relevant"] is False


def test_unparseable_reply_reports_nothing(fake):
    rep, call = _run(fake, [FEB, NOV], "not json")
    assert rep["status"] == "unparsed" and rep["items"] == [] and call is not None


def test_at_most_five_items(fake):
    it = _item(1, 2, "60 seconds", "30 seconds", "poll every 60 seconds", "Harborline polls every 30 seconds",
               "change_over_time")
    rep, _ = _run(fake, [FEB, NOV], {"conflicts": [it] * 7})
    assert len(rep["items"]) <= 5


def test_bad_mode_raises():
    with pytest.raises(ValueError):
        conflicts.run(Q, [FEB, NOV], NAMES, "repair", "wandb", "m")


# --- integration through Redstring.ask (shared fake client and corpus from test_scope) ---------------------------

from research.phase5_checks.test_scope import rs  # noqa: E402,F401  (fixture)


def _conflict_calls(sent):
    return [m for m in sent if m[0]["content"] == conflicts.SYSTEM]


@pytest.mark.skip(reason="the check is not wired into ask since 0.5.0 (run v0.4.1 to reproduce)")
def test_v01_v02_and_label_mode_make_no_conflict_call(rs):  # noqa: F811
    for kw in ({}, {"profile": "v0.2"}, {"style": "label", "profile": "v0.2", "conflict_check": "report"}):
        a = rs.ask("What did the 2 December meeting decide?", **kw)
        assert a.conflicts is None
    assert not _conflict_calls(rs.sent)


@pytest.mark.skip(reason="the check is not wired into ask since 0.5.0 (run v0.4.1 to reproduce)")
def test_report_mode_keeps_the_answer_text(rs):  # noqa: F811
    off = rs.ask("What did the 2 December meeting decide?", profile="v0.2")
    on = rs.ask("What did the 2 December meeting decide?", profile="v0.2", conflict_check="report")
    assert on.text == off.text and on.settings["conflict_check"] == "report"
    assert on.conflicts["status"] in ("ok", "skipped")
    if on.conflicts["status"] == "ok":
        assert "conflicts" in on.usage and on.conflicts["items"] == [] and sum(on.conflicts["dropped"].values()) == 1
