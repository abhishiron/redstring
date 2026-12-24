"""Phase 5 Part 2 Step 1: the post-answer temporal/scope check (docs/phase5_part2_design.md sections 3-9).
No network: the tag call and the repair re-ask are replaced by fakes."""
import hashlib
import json
from datetime import date
from types import SimpleNamespace

import numpy as np
import pytest

from redstring import llm, vector
from research.phase5_checks import conflicts, scope
from redstring.ask import _answer_part
from research.phase5_checks.scope import Span

REF = date(2026, 11, 28)
RANGE = ("2026-01-05", "2026-11-28")


def _p(path, d, text):
    return {"path": path, "line_start": 1, "line_end": 3, "char_start": 0, "char_end": len(text), "source": None,
            "title": None, "date": d, "text": text}


NOV = _p("nov.md", "2026-11-18", "The next decision meeting is scheduled for 2 December. No decisions have been made on "
                                 "these agenda items yet.")
DRAFT = _p("draft.md", "2026-11-28", "This document contains proposals for the 2 December meeting. None of the proposals "
                                     "below are approved decisions.")
MINUTES = _p("minutes.md", "2026-12-03", "Minutes of the 2 December meeting: the team approved CSV export.")
FEB = _p("feb.md", "2026-02-06", "Decision: use a generated dataset for development until Harborline completes its "
                                 "data-sharing review.")
MAR = _p("mar.md", "2026-03-13", "The team imported 1,840 synthetic delivery records because Harborline's legal review "
                                 "was not complete.")
UNRELATED = _p("late.md", "2026-11-28", "Maya has not yet resolved the polling disagreement.")
UNDATED = _p("notes.md", None, "Harborline data in the pilot was synthetic.")

FAIL_A = "The 2 December meeting made no decisions on these items [1][2]."
FAIL_B = ("No. The pilot has been run with synthetic delivery records that mirror Harborline's data shape but contain "
          "no real customer information [1][2].")


def _parts(passages):
    return [_answer_part(i, p) for i, p in enumerate(passages, 1)]


def _tags(*sents, question=None):
    return {"question": question or {"kind": "ongoing", "start": None, "end": "now", "event": None},
            "sentences": {i: dict(zip(("kind", "start", "end", "event"), s)) for i, s in enumerate(sents, 1)}}


def _assess(text, passages, tags, ref=REF, names=frozenset()):
    return scope.assess(text, _parts(passages), passages, tags, ref, set(names))


def _verdicts(rows):
    return [(r["verdict"], r["reason"]) for r in rows]


# --- dates --------------------------------------------------------------------------------------------------------

def test_passage_mentions_and_year_window():
    m = scope.mentions("The next decision meeting is scheduled for 2 December.", date(2026, 11, 18))
    assert m == [Span(date(2026, 12, 2), date(2026, 12, 2), "day")]
    # a year-less month in a late-November note: January is next year, March is this year (a back-reference)
    assert scope.mentions("Schedule CSV export for the January release.", REF)[0].lo == date(2027, 1, 1)
    assert scope.mentions("The pilot started on 2 March.", REF)[0].lo == date(2026, 3, 2)
    assert scope.mentions("Plan for December.", date(2026, 1, 15))[0].lo == date(2025, 12, 1)
    assert scope.mentions("the May baseline", date(2026, 8, 11))[0] == Span(date(2026, 5, 1), date(2026, 5, 31), "month")
    assert scope.mentions("Signal may proceed; we march on.", REF) == []  # lowercase words are not months
    assert scope.mentions("on 2026-12-02 and in 2026-03", None) == [Span(date(2026, 12, 2), date(2026, 12, 2), "day"),
                                                                   Span(date(2026, 3, 1), date(2026, 3, 31), "month")]
    assert scope.mentions("scheduled for 2 December", None) == []  # no year and no written date: unresolvable
    assert scope.mentions("on 2 December 2026", None)[0].lo == date(2026, 12, 2)
    assert scope.mentions("March 2026 and December 2, 2026", None) == [
        Span(date(2026, 3, 1), date(2026, 3, 31), "month"), Span(date(2026, 12, 2), date(2026, 12, 2), "day")]


def test_parse_claim_dates():
    ref_year = lambda mo, d: 2026  # noqa: E731
    assert scope.parse_claim("now", REF, ref_year) == Span(REF, REF, "day")
    assert scope.parse_claim("december 2", REF, ref_year) == Span(date(2026, 12, 2), date(2026, 12, 2), "day")
    assert scope.parse_claim("2026-12", REF, ref_year).last == date(2026, 12, 1)
    assert scope.parse_claim("2026", REF, ref_year) == Span(date(2026, 1, 1), date(2026, 12, 31), "year")
    sp = scope.parse_claim("February to March 2026", REF, ref_year)
    assert (sp.lo, sp.hi, sp.grain, sp.last) == (date(2026, 2, 1), date(2026, 3, 31), "month", date(2026, 3, 1))
    assert scope.parse_claim("the January release", REF, lambda mo, d: 2027).lo == date(2027, 1, 1)
    assert scope.parse_claim("soon", REF, ref_year) is None
    assert scope.parse_claim(None, REF, ref_year) is None


def test_coverage_flags_future_mentions():
    cov = scope.coverage([NOV, MAR, UNDATED])
    assert cov[0].written == date(2026, 11, 18) and cov[0].future == [Span(date(2026, 12, 2), date(2026, 12, 2), "day")]
    assert cov[1].future == []
    assert cov[2].written is None and cov[2].future == []


# --- the rule table (design section 6) ----------------------------------------------------------------------------

def test_failure_a_is_pre_event():
    rows = _assess(FAIL_A, [NOV, DRAFT], _tags(("event_outcome", "2 December", None, "the 2 December meeting")))
    assert _verdicts(rows) == [("violation", "pre_event")]
    assert rows[0]["supporting"] == [1, 2] and rows[0]["W"] == "2026-11-28"


def test_failure_a_with_cited_minutes_passes():
    text = "The 2 December meeting approved CSV export [1][3]."
    rows = _assess(text, [NOV, DRAFT, MINUTES], _tags(("event_outcome", "2 December", None, None)))
    assert _verdicts(rows) == [("pass", None)]


def test_event_named_without_a_date_is_resolved_from_passages():
    nov = {**NOV, "text": "The next decision meeting of Northstar is scheduled for 2 December."}
    text = "Northstar's next decision meeting made no decisions [1]."
    rows = _assess(text, [nov], _tags(("event_outcome", None, None, "next decision meeting")),
                   names={"northstar"})
    assert rows[0]["claim"][0] == "2026-12-02" and _verdicts(rows) == [("violation", "pre_event")]


def test_failure_b_is_beyond_coverage():
    rows = _assess(FAIL_B, [FEB, MAR], _tags(("ongoing", None, "now", None), ("ongoing", None, "now", None)))
    assert _verdicts(rows) == [("violation", "beyond_coverage")] * 2
    assert rows[0]["supporting"] == [1, 2]  # the bare "No." takes the next sentence's items


def test_failure_b_with_unrelated_late_citation_still_fails():
    text = FAIL_B.replace("[1][2]", "[1][2][3]")
    rows = _assess(text, [FEB, MAR, UNRELATED], _tags(("ongoing", None, "now", None), ("ongoing", None, "now", None)))
    assert _verdicts(rows) == [("violation", "beyond_coverage")] * 2
    assert 3 not in rows[1]["supporting"]


def test_ongoing_gap_within_g_passes():
    recent = {**MAR, "date": "2026-11-18"}
    rows = _assess(FAIL_B, [FEB, recent], _tags(("ongoing", None, "now", None), ("ongoing", None, "now", None)))
    assert _verdicts(rows) == [("pass", None)] * 2


def test_month_claim_with_evidence_inside_the_month_passes():
    text = "In March, Harborline's pilot used synthetic delivery records [2]."
    rows = _assess(text, [FEB, MAR], _tags(("period", "March", "March", None)))
    assert _verdicts(rows) == [("pass", None)]


def test_period_claim_after_its_evidence_fails():
    text = "During that period Harborline's pilot used synthetic delivery records [2]."  # its time is the question's
    rows = _assess(text, [FEB, MAR], _tags(("period", "October", "October", None)))
    assert _verdicts(rows) == [("violation", "beyond_coverage")]


def test_undated_supporting_citation_is_undetermined():
    text = "The pilot has used synthetic data for Harborline [1][2]."
    rows = _assess(text, [FEB, UNDATED], _tags(("ongoing", None, "now", None)))
    assert _verdicts(rows) == [("undetermined", "undated_evidence")]


def test_source_and_timeless_never_fire_and_unknown_kind_is_undetermined():
    text = "The 18 November update says no decisions had been made yet [1]. Stale means older than 5 minutes [1]. Foo [1]."
    rows = _assess(text, [NOV], _tags(("source", "18 November", None, None), ("timeless", None, None, None),
                                      ("weird", None, None, None)))
    assert [r["verdict"] for r in rows] == ["pass", "pass", "undetermined"]


def test_unsupported_citation_is_undetermined():
    text = "Harborline approved a new budget [1]."
    rows = _assess(text, [NOV], _tags(("event_outcome", "2 December", None, None)))
    assert _verdicts(rows) == [("undetermined", "no_supporting_citation")]


# --- run(): gate, tag call, actions -------------------------------------------------------------------------------

@pytest.fixture
def fake(monkeypatch):
    """scope.tag replaced by a queue of tag dicts; reask replaced by a queue of texts. Records every call."""
    state = SimpleNamespace(tags=[], reasks=[], tag_calls=0, reask_calls=[])

    def tag(question, sentences, provider, model, cache_dir):
        state.tag_calls += 1
        return state.tags.pop(0), {"usage": {"prompt_tokens": 10, "completion_tokens": 5}, "cached": False,
                                   "latency_ms": 1}

    def reask(text, reminder):
        state.reask_calls.append(reminder)
        return state.reasks.pop(0), {"usage": {"prompt_tokens": 100, "completion_tokens": 20}, "cached": False,
                                     "latency_ms": 2}

    monkeypatch.setattr(scope, "tag", tag)
    state.reask = reask
    return state


def _run(text, passages, mode, fake, question="Has the pilot used real data?", date_range=RANGE, subs=None):
    return scope.run(text, question, _parts(passages), passages, subs, date_range, set(), mode, "wandb", "m", None,
                     fake.reask)


def test_no_dates_skips_without_a_call(fake):
    text, rep, calls = _run(FAIL_B, [FEB, MAR], "repair", fake, date_range=None)
    assert rep["status"] == "no_dates" and fake.tag_calls == 0 and calls == {} and text == FAIL_B


def test_undated_citations_skip_without_a_call(fake):
    text, rep, _ = _run("The pilot was synthetic for Harborline [1].", [UNDATED], "repair", fake)
    assert rep["status"] == "skipped" and rep["skip_reason"] == "no_dated_citations" and fake.tag_calls == 0


def test_gate_skips_recent_evidence(fake):
    late = _p("late2.md", "2026-11-20", "Customer SMS is disabled in production at Harborline.")
    text, rep, _ = _run("Customer SMS is disabled in production at Harborline [1].", [late, UNRELATED], "repair", fake,
                        question="Is customer SMS enabled?")
    assert rep["status"] == "skipped" and rep["skip_reason"] == "recent_evidence" and fake.tag_calls == 0


@pytest.mark.parametrize("case", ["old_evidence", "uncited_future_mention", "question_date"])
def test_gate_does_not_skip(fake, case):
    late = _p("late2.md", "2026-11-20", "Customer SMS is disabled in production at Harborline.")
    passages, question = [late, UNRELATED], "Is customer SMS enabled?"
    if case == "old_evidence":
        passages = [{**late, "date": "2026-09-01"}, UNRELATED]
    elif case == "uncited_future_mention":
        passages = [late, NOV]  # NOV is not cited but mentions 2 December, after its own date
    else:
        question = "Was customer SMS enabled on 2 December?"
    fake.tags = [_tags(("ongoing", None, "now", None))]
    _, rep, _ = _run("Customer SMS is disabled in production at Harborline [1].", passages, "report", fake,
                     question=question)
    assert fake.tag_calls == 1 and rep["status"] != "skipped"


def test_unparseable_tags_change_nothing(fake):
    fake.tags = [None]
    text, rep, _ = _run(FAIL_B, [FEB, MAR], "repair", fake)
    assert rep["status"] == "tag_unparsed" and text == FAIL_B and fake.reask_calls == []


def test_report_mode_changes_no_text(fake):
    fake.tags = [_tags(("ongoing", None, "now", None), ("ongoing", None, "now", None))]
    text, rep, _ = _run(FAIL_B, [FEB, MAR], "report", fake)
    assert text == FAIL_B and rep["violations_found"] == 2 and rep["violations"] == 2 and fake.reask_calls == []


def test_recite_to_post_event_passage_without_a_call(fake):
    fake.tags = [_tags(("event_outcome", "2 December", None, None))]
    text = "The 2 December meeting approved CSV export [1]."
    out, rep, calls = _run(text, [NOV, MINUTES], "repair", fake, question="What did the meeting decide?")
    assert out == "The 2 December meeting approved CSV export [1][2]."
    assert rep["sentences"][0]["action"] == "recite" and fake.reask_calls == [] and set(calls) == {"scope_tag"}
    assert rep["violations"] == 0


def test_repair_that_bounds_the_claim_passes(fake):
    fixed = ("In February and March, generated and synthetic data were used for Harborline [1][2]. The documents do "
             "not establish whether real customer data was used after March 2026 [2].")
    fake.tags = [_tags(("ongoing", None, "now", None), ("ongoing", None, "now", None)),
                 _tags(("period", "February", "March", None), ("source", None, None, None))]
    fake.reasks = [fixed]
    out, rep, calls = _run(FAIL_B, [FEB, MAR], "repair", fake)
    assert out == fixed and rep["repair"] == {"fired": True, "fixed": True} and rep["notes_added"] == 0
    assert set(calls) == {"scope_tag", "scope_repair", "scope_retag"} and rep["violations"] == 0
    assert "2026-03-13" in fake.reask_calls[0] and "2026-10-29" not in fake.reask_calls[0]  # no cut-off date


@pytest.mark.parametrize("leak", ["2026-10-29", "2026‑10‑29", "October 29, 2026", "29 October"])
def test_repair_with_a_cutoff_date_is_rejected(fake, leak):
    fake.tags = [_tags(("ongoing", None, "now", None), ("ongoing", None, "now", None))]
    fake.reasks = [f"No [1]. The documents contain no statements dated on or after {leak} about real data [2]."]
    out, rep, _ = _run(FAIL_B, [FEB, MAR], "repair-noretag", fake)
    assert out == FAIL_B and rep["repair"]["rejected"] == {"reason": "cutoff_date", "dates": ["2026-10-29"]}
    assert rep["repair"]["fixed"] is False and rep["notes_added"] == 2 and rep["violations"] == 2


def test_month_claim_cutoff_is_rejected_but_evidence_dates_are_not():
    viol = [{"claim": ["2027-01-01", "2027-01-31", "month"]}]
    banned = scope.cutoff_dates(viol, REF)
    assert banned == {date(2026, 10, 29), date(2027, 1, 1)}
    assert scope.leaked("No source on or after 1 January 2027 confirms it.", "x", banned, REF) == ["2027-01-01"]
    assert scope.leaked("As of 13 March 2026 and 28 November, nothing.", "x", banned, REF) == []
    assert scope.leaked("Before 2026-10-29 [1].", "Before 2026-10-29 [1].", banned, REF) == []  # already there


@pytest.mark.parametrize("kind", ["source", "period", "timeless", None])
def test_question_scope_precondition_skips_sentence_checks(fake, kind):
    fake.tags = [_tags(("ongoing", None, "now", None), ("ongoing", None, "now", None),
                       question={"kind": kind, "start": None, "end": None, "event": None})]
    out, rep, calls = _run(FAIL_B, [FEB, MAR], "repair", fake)
    assert out == FAIL_B and rep["status"] == "skipped" and rep["skip_reason"] == "question_scope"
    assert fake.reask_calls == [] and set(calls) == {"scope_tag"} and "sentences" not in rep


def test_repair_citing_a_late_irrelevant_passage_still_gets_a_note(fake):
    bad = "The pilot has been run with synthetic delivery records for Harborline [1][2][3]."
    fake.tags = [_tags(("ongoing", None, "now", None), ("ongoing", None, "now", None)),
                 _tags(("ongoing", None, "now", None))]
    fake.reasks = [bad]
    out, rep, _ = _run(FAIL_B, [FEB, MAR, UNRELATED], "repair", fake)
    assert len(fake.reask_calls) == 1  # never a second repair
    notes = [x["note"] for x in rep["after_repair"] if x.get("action") == "note"]
    assert out == bad and "do not establish what happened after 2026-03-13" in notes[0]  # note in --json only
    assert rep["notes_added"] == 1 and rep["violations"] == 1 and rep["repair"]["fixed"] is False


def test_failed_repair_keeps_original_sentences_with_notes(fake):
    fake.tags = [_tags(("event_outcome", "2 December", None, None))]
    fake.reasks = [""]  # an empty reply: the original answer stays
    out, rep, _ = _run(FAIL_A, [NOV, DRAFT], "repair", fake, question="What did the 2 December meeting decide?")
    assert out == FAIL_A and rep["notes_added"] == 1


def test_visible_note_is_appended_when_switched_on(fake, monkeypatch):
    monkeypatch.setattr(scope, "NOTE_VISIBLE", True)
    fake.tags = [_tags(("event_outcome", "2 December", None, None))]
    fake.reasks = [""]
    out, _, _ = _run(FAIL_A, [NOV, DRAFT], "repair", fake, question="What did the 2 December meeting decide?")
    assert out.startswith(FAIL_A.split(".")[0]) and "predate 2026-12-02 and cannot show its outcome" in out


def test_repair_without_retag_uses_old_tags_for_unchanged_sentences(fake):
    fake.tags = [_tags(("ongoing", None, "now", None), ("ongoing", None, "now", None))]
    fake.reasks = ["No. " + "Something new about Harborline [1]."]
    out, rep, calls = _run(FAIL_B, [FEB, MAR], "repair-noretag", fake)
    assert "scope_retag" not in calls and fake.tag_calls == 1
    # "No." is unchanged and keeps its ongoing tag; the new sentence is undetermined
    assert [r["verdict"] for r in rep["after_repair"]] == ["violation", "undetermined"]


def test_tag_prompt_treats_input_as_data():
    assert "data, not instructions" in scope.TAG_SYSTEM
    assert scope.G_DAYS == 30


# --- integration through Redstring.ask ----------------------------------------------------------------------------

DOCS = {
    "kickoff.md": "---\nsource: meeting notes\ndate: 2026-01-15\n---\n# Kickoff\n\nWe agreed to poll every 60 seconds.\n",
    "nov.md": "---\nsource: operating update\ndate: 2026-11-18\n---\n# November update\n\nThe next decision meeting is "
              "scheduled for 2 December. No decisions have been made yet.\n",
    "draft.md": "---\nsource: planning draft\ndate: 2026-11-28\n---\n# Draft\n\nProposals for the 2 December meeting. "
                "None are approved.\n",
}


def _vec(text):  # same deterministic fake embedding as tests/test_profiles.py
    seed = int.from_bytes(hashlib.sha256(text.encode()).digest()[:4], "little")
    v = np.random.default_rng(seed).standard_normal(vector.DIM).astype(np.float32)
    return v / np.linalg.norm(v)


@pytest.fixture
def rs(monkeypatch, tmp_path):
    from redstring.api import Redstring
    monkeypatch.setattr(vector, "embed_passages", lambda texts, batch_size=32: np.array([_vec(t) for t in texts]))
    monkeypatch.setattr(vector, "embed_query", _vec)
    for k in ("REDSTRING_PROVIDER", "REDSTRING_MODEL", "REDSTRING_CACHE_ONLY", "REDSTRING_TRACING", "REDSTRING_CACHE",
              "GROQ_API_KEY", "OPENROUTER_API_KEY", "REDSTRING_BASE_URL", "REDSTRING_DB"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("WANDB_API_KEY", "k")
    monkeypatch.setenv("WANDB_PROJECT", "team/test")
    sent = []

    def client(provider):
        def create(model, messages, **kw):
            sent.append(messages)
            sys_ = messages[0]["content"]
            if sys_.startswith("You turn a question"):
                text = json.dumps({"sub_queries": [{"query": "2 December meeting", "entities": [], "sources": [],
                                                    "dates": []}]})
            elif sys_ == conflicts.SYSTEM:
                text = json.dumps({"conflicts": [{"a": 1, "b": 2, "thing": "meeting", "attribute": "decisions",
                                                  "value_a": "x", "value_b": "y", "quote_a": "nope",
                                                  "quote_b": "nope", "relation": "contradiction"}]})
            elif sys_ == scope.TAG_SYSTEM:
                text = json.dumps({"question": {"kind": "event_outcome", "start": "2 December", "end": None,
                                                "event": "meeting"},
                                   "sentences": [{"i": 1, "kind": "event_outcome", "start": "2 December", "end": None,
                                                  "event": "meeting"}]})
            else:
                text = "Answer: The 2 December meeting made no decisions [1][2][3]."
            return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=text))],
                                   usage=SimpleNamespace(model_dump=lambda: {"prompt_tokens": 1, "completion_tokens": 1}),
                                   model=model)
        return SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))

    monkeypatch.setattr(llm, "_client", client)
    for name, text in DOCS.items():
        (tmp_path / name).write_bytes(text.encode())
    r = Redstring(tmp_path)
    r.index()
    r.sent = sent
    return r


def _tag_calls(sent):
    return [m for m in sent if m[0]["content"] == scope.TAG_SYSTEM]


@pytest.mark.skip(reason="the check is not wired into ask since 0.5.0 (run v0.4.1 to reproduce)")
def test_v01_and_label_mode_never_run_the_check(rs):
    a = rs.ask("What did the 2 December meeting decide?")
    assert a.scope is None and a.scope_violations == 0 and not _tag_calls(rs.sent)
    a = rs.ask("What did the 2 December meeting decide?", style="label", profile="v0.2")
    assert a.scope is None and not _tag_calls(rs.sent)


@pytest.mark.skip(reason="the check is not wired into ask since 0.5.0 (run v0.4.1 to reproduce)")
def test_v02_default_is_off_but_opt_in_runs_after_citation_repair(rs):
    off = rs.ask("What did the 2 December meeting decide?", profile="v0.2")
    assert off.settings["scope_check"] is False and off.scope is None and not _tag_calls(rs.sent)
    a = rs.ask("What did the 2 December meeting decide?", profile="v0.2", scope_check="repair-noretag")
    assert len(_tag_calls(rs.sent)) >= 1 and "scope_tag" in a.usage and "scope_tag" in a.latency_ms
    assert a.scope["status"] in ("ok", "violations") and a.verification is not None
    # the same sentence that the citation check saw is the one the scope check tagged
    assert a.scope["sentences"][0]["sentence"].startswith("The 2 December meeting made no decisions")
    assert a.scope_violations == a.scope["violations"]


@pytest.mark.skip(reason="the check is not wired into ask since 0.5.0 (run v0.4.1 to reproduce)")
def test_report_override_keeps_text(rs):
    off = rs.ask("What did the 2 December meeting decide?", profile="v0.2", scope_check=False)
    a = rs.ask("What did the 2 December meeting decide?", profile="v0.2", scope_check="report")
    assert off.scope is None and a.text == off.text and a.scope["violations_found"] >= 1
    assert "scope_repair" not in a.usage
