"""Phase 5 pieces: profiles, citation repair, latest flag and dates, temporal note, document-ordered context,
evidence-first split, sentences-v2 chunker, .redstringignore, the index's chunker key, and a v0.2 ask end to end."""
import json
import re
from datetime import date

import pytest
from test_profiles import calls  # noqa: F401  (fixture: fake embeddings and LLM, the DOCS folder)

from redstring import ask as ask_mod, cli
from redstring import decompose, ingest, llm, profiles, segment, verify
from redstring.api import Redstring
from redstring.store import Store

PARTS = ["[1] a.md:1-2 | 2026-01-15\nPolling is every 60 seconds. Omar owns the plan.",
         "[2] b.md:3-4 | 2026-11-18\nHarborline polling is 30 seconds for now."]


# profiles ---------------------------------------------------------------------------------------------------------
def test_profiles_default_and_overrides():
    assert profiles.DEFAULT == "v0.5" and profiles.settings() == {**profiles.PROFILES["v0.1"], "retrieval": "hybrid"}
    assert profiles.settings("v0.2", recency_boost=0.1)["recency_boost"] == 0.1
    with pytest.raises(ValueError):
        profiles.settings("v0.2", no_such=1)
    with pytest.raises(ValueError):
        profiles.settings("v9")
    assert [profiles.parse_value(v) for v in ("true", "0.05", "3", "by_document")] == [True, 0.05, 3, "by_document"]
    assert set(profiles.LABEL_KEYS) <= set(profiles.PROFILES["v0.2"])



def test_removed_check_settings_are_ignored_with_a_warning(calls, tmp_path):  # noqa: F811
    """0.5.0 removed scope_check, conflict_check and grade_evidence (design E): accepted and ignored for one release."""
    for name, value in (("scope_check", "report"), ("conflict_check", "report"), ("grade_evidence", True)):
        with pytest.warns(FutureWarning, match=f"{name}.*deprecated and ignored"):
            assert profiles.settings("v0.2", **{name: value}) == profiles.PROFILES["v0.2"]
    rs = Redstring(tmp_path)
    rs.index()
    plain = rs.ask("What did the December 2 meeting decide about polling?", profile="v0.1")
    n = len(calls)
    with pytest.warns(FutureWarning, match="scope_check"):
        old = rs.ask("What did the December 2 meeting decide about polling?", profile="v0.1", scope_check="repair")
    assert old.text == plain.text and len(calls) == n  # same answer, served from the cache, no extra call
    assert not hasattr(old, "scope") and "scope_check" not in old.settings
    with pytest.warns(FutureWarning, match="grade_evidence"):
        assert cli.main(["ask", "What did the December 2 meeting decide about polling?", "--profile", "v0.1",
                         "--set", "grade_evidence=true", "--db", str(tmp_path / ".redstring" / "redstring.db")]) == 0

# citation repair --------------------------------------------------------------------------------------------------
def test_set_cites():
    assert verify.set_cites("Polling is 30 seconds [1].", [2]) == "Polling is 30 seconds [2]."


def test_apply_recites_marks_and_keeps_every_sentence():
    answer = ("Harborline polls every 30 seconds [1]. The budget is 45 dollars [2].\n\n"
              "Sources:\n[1] a.md 45")
    text, rep = verify.apply(answer, PARTS, {"Harborline", "Omar"})
    assert "Harborline polls every 30 seconds [2]." in text  # re-cited to the passage that has the number
    assert verify.MARK not in text and "The budget is 45 dollars [2]." in text  # reported, not marked (default)
    assert rep["unsupported"] == ["The budget is 45 dollars [2]."]
    marked, _ = verify.apply(answer, PARTS, {"Harborline", "Omar"}, mark=True)
    assert "The budget is 45 dollars [2]. " + verify.MARK in marked
    assert rep["recited"][0]["from"] == [1] and rep["recited"][0]["to"] == [2]
    assert text.endswith("Sources:\n[1] a.md 45")  # nothing after Sources: is touched
    assert len(verify.sentences(text.split("Sources:")[0])) == 2  # nothing dropped


def test_llm_check_marks_and_recites(monkeypatch):
    replies = {"results": [{"i": 1, "supported": False, "passage": 2}, {"i": 2, "supported": False, "passage": None}]}
    seen = {}

    def fake_complete(task, messages, **kw):
        seen.update(kw, user=messages[1]["content"])
        return {"text": json.dumps(replies), "usage": {"prompt_tokens": 10, "completion_tokens": 5}, "cached": False,
                "latency_ms": 7}

    monkeypatch.setattr(llm, "complete", fake_complete)
    answer = "The team prefers slower polling [1]. Ownership is shared [1]."
    text, rep = verify.llm_check(answer, PARTS, "wandb", "m")
    assert seen["prompt_version"] == verify.LLM_PROMPT_VERSION and seen["temperature"] == 0
    assert "The team prefers slower polling [2]." in text and "Ownership is shared [1]." in text
    assert verify.MARK not in text
    assert rep["checked"] == 2 and rep["usage"]["prompt_tokens"] == 10 and len(rep["unsupported"]) == 1
    marked, _ = verify.llm_check(answer, PARTS, "wandb", "m", mark=True)
    assert "Ownership is shared [1]. " + verify.MARK in marked


def test_no_recite_on_names_alone():
    """A sentence whose only checkable items are names is never moved to another passage (too loose on news text)."""
    answer = "Omar leads Harborline polling [2]."  # [2] lacks "Omar"; [1] has it, but names alone do not re-cite
    text, rep = verify.apply(answer, PARTS, {"harborline", "omar"})  # corpus names are lowercase
    assert text == answer and rep["recited"] == [] and rep["unsupported"] == [answer]


def test_abstention_answers_must_cite():
    """Every answer cites, including "the documents do not establish this" (prompt rule, v0.2 and its evidence part)."""
    assert "Never give an answer without citations" in ask_mod.ANSWER_SYSTEM_V2
    assert "also when the answer is that the documents do not establish something" in ask_mod.EVIDENCE_FIRST
    assert ask_mod.ANSWER_PROMPTS["v2"][0] == "answer-cited-v2.1"


# decomposition: latest flag and dates -----------------------------------------------------------------------------
def test_latest_flag_and_docs_v2_prompt():
    assert decompose._latest_flag('```json\n{"latest": true, "sub_queries": []}\n```')
    assert not decompose._latest_flag('{"latest": "yes"}') and not decompose._latest_flag("not json")
    v1, v2 = (decompose.docs_system(["notes"], ("2026-01-01", "2026-11-28"), v) for v in ("docs-v1", "docs-v2"))
    assert "latest" not in v1 and '"latest": false' in v2


@pytest.mark.parametrize("d, want", [
    ({"text": "December 2", "value": ""}, date(2026, 12, 2)),  # no year in the question: the corpus's latest year
    ({"text": "2 Dec", "value": "?"}, date(2026, 12, 2)),
    ({"text": "Dec 2, 2025", "value": ""}, date(2025, 12, 2)),
    ({"text": "x", "value": "2026-03-04"}, date(2026, 3, 4)),
    ({"text": "x", "value": "2026-03"}, date(2026, 3, 1)),
    ({"text": "x", "value": "2026-03-04..2026-03-09"}, date(2026, 3, 4)),
])
def test_sub_dates(d, want):
    assert decompose.sub_dates([{"dates": [d]}], 2026) == [want]


def test_temporal_note_without_year_in_question():
    passages = [{"date": "2026-01-15"}, {"date": "2026-11-28T09:00"}, {"date": None}]
    subs = [{"query": "q", "dates": [{"text": "December 2", "value": ""}]}]
    note = ask_mod.temporal_note(passages, subs, ("2026-01-15", "2026-11-28"))
    assert "2026-01-15 to 2026-11-28" in note and "2026-12-02, which is later than every passage" in note
    assert "later" not in ask_mod.temporal_note(passages, [{"dates": [{"value": "2026-11-01"}]}],
                                                ("2026-01-15", "2026-11-28"))
    assert ask_mod.temporal_note([{"date": None}], subs, None) is None


def test_v2_answer_prompt_has_the_event_rule():
    assert "before an event cannot establish" in ask_mod.ANSWER_SYSTEM_V2


# context order ----------------------------------------------------------------------------------------------------
def test_merge_text_drops_overlap_and_repeated_header():
    assert ask_mod.merge_text("one two three four five six", "four five six seven") == "one two three four five six seven"
    a = "| P | R |\n|---|---|\n| x | 1 |"
    assert ask_mod.merge_text(a, "| P | R |\n|---|---|\n| y | 2 |") == a + "\n| y | 2 |"


def _c(path, date_, start, end, text, line=1):
    return {"path": path, "date": date_, "char_start": start, "char_end": end, "text": text, "line_start": line,
            "line_end": line + 1, "title": None, "source": None}


def test_document_passages_order_and_merge():
    ranked = [_c("new.md", "2026-11-18", 0, 50, "new"), _c("undated.md", None, 0, 10, "u"),
              _c("old.md", "2026-01-15", 100, 150, "old b", 5), _c("old.md", "2026-01-15", 40, 101, "old a", 3)]
    ps = ask_mod.document_passages(ranked)
    assert [p["path"] for p in ps] == ["old.md", "new.md", "undated.md"]  # oldest first, undated last
    assert ps[0]["text"] == "old a old b" and (ps[0]["line_start"], ps[0]["line_end"]) == (3, 6)


def test_split_evidence():
    ev, ans = ask_mod.split_evidence("Evidence:\n[1] 2026-01-15: 60 s\nAnswer:\nPolling is 60 seconds [1].")
    assert ev.startswith("Evidence:") and ans == "Polling is 60 seconds [1]."
    assert ask_mod.split_evidence("Just an answer [1].") == (None, "Just an answer [1].")


# sentences-v2 chunker ---------------------------------------------------------------------------------------------
BODY = ("# Plan\n\n" + " ".join(f"Sentence number {i} has exactly seven words." for i in range(30)) + "\n\n"
        "## Owners\n\n| Person | Area |\n|---|---|\n" + "".join(f"| P{i} | area {i} with words |\n" for i in range(40)))


def test_sentences_v2_never_cuts_inside_a_sentence_and_offsets_are_exact():
    chunks = segment.chunk(BODY, "sentences-v2")
    assert len(chunks) > 3
    for text, s, e, heading in chunks:
        assert BODY[s:e] in text  # the slice as written (a repeated table header may precede it)
        assert BODY[e - 1] in ".|" or BODY[e - 1].isalnum()  # ends at a sentence or row end
        assert not text.startswith("ntence") and len(re.findall(r"\w[\w'’.,%-]*", BODY[s:e])) <= segment.MAX_WORDS + 10
    sent = [c for c in chunks if "Sentence" in c[0] and "|" not in c[0]]
    assert all(c[0].rstrip().endswith(".") for c in sent) and sent[0][3] is None and sent[1][3] == "Plan"  # a chunk that starts at its heading holds it in the text


def test_sentences_v2_repeats_table_header():
    rows = [c for c in segment.chunk(BODY, "sentences-v2") if "| Person" not in BODY[c[1]:c[2]] and "| P" in c[0]]
    assert len(rows) == 2
    assert rows and all(c[0].startswith("| Person | Area |\n|---|---|") for c in rows)
    assert rows[-1][3] == "Owners"


def test_sentences_v2_long_sentence_falls_back_to_word_windows():
    body = "Start " + "word " * 400 + "end."
    chunks = segment.chunk(body, "sentences-v2")
    assert len(chunks) > 1 and chunks[0][1] == 0 and chunks[-1][2] == len(body)


def test_words_v1_unchanged():
    assert segment.chunk(BODY, "words-v1") == [(t, s, e, None) for t, s, e in ask_mod.vector.windows(BODY)]
    with pytest.raises(ValueError):
        segment.chunk(BODY, "nope")


# .redstringignore -------------------------------------------------------------------------------------------------
def test_redstringignore(tmp_path):
    for p in ("a.md", "drafts/b.md", "keep/drafts/c.md", "notes/README.md", "x/y/z.txt"):
        (tmp_path / p).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / p).write_text("t", encoding="utf-8")
    (tmp_path / ".redstringignore").write_text("# comment\ndrafts/\nREADME.md\nx/y\n!keep/drafts/c.md\n",
                                               encoding="utf-8")
    ignored: list[str] = []
    kept = [ingest.rel_path(p, tmp_path) for p in ingest.scan(tmp_path, ignored)]
    assert kept == ["a.md", "keep/drafts/c.md"]
    assert sorted(ignored) == ["drafts/b.md", "notes/README.md", "x/y/z.txt"]


# index chunker key ------------------------------------------------------------------------------------------------
def test_store_chunker_key(tmp_path):
    db = tmp_path / "s.db"
    assert Store(db, create=True, chunker="sentences-v2").chunker == "sentences-v2"
    assert Store(db).chunker == "sentences-v2"
    with pytest.raises(RuntimeError, match="chunker"):
        Store(db, chunker="words-v1")
    old = Store(tmp_path / "old.db", create=True)
    old.db.execute("DELETE FROM meta WHERE key = 'chunker'")
    old.commit()
    old.close()
    assert Store(tmp_path / "old.db").chunker == "words-v1"  # built before Phase 5


# v0.2 end to end (fake LLM) ---------------------------------------------------------------------------------------
def test_v02_ask_end_to_end(calls, tmp_path, monkeypatch):  # noqa: F811
    rs = Redstring(tmp_path, chunker="sentences-v2")
    report = rs.index()
    assert report.chunker == "sentences-v2"
    a1 = rs.ask("What did the December 2 meeting decide about polling?", profile="v0.1")
    a2 = rs.ask("What did the December 2 meeting decide about polling?", profile="v0.2")
    assert a1.profile == "v0.1" and a2.profile == "v0.2"
    last = calls[-1]
    sys2, user2 = last[0]["content"], last[1]["content"]
    assert "before an event cannot establish" in sys2 and "Evidence:" in sys2
    assert "Dates: the passages below are dated" in user2 and "2026-12-02" in user2
    assert a2.settings["context_order"] == "by_document" and a2.settings["recency_applied"] == 0.0  # no latest flag
    assert set(a2.latency_ms) >= {"decompose", "answer", "local"}
    d = a2.to_dict()
    assert "unsupported_count" in d and "verification" in d


def test_cli_set_and_profile(calls, tmp_path, monkeypatch, capsys):  # noqa: F811
    from redstring import cli
    Redstring(tmp_path).index()
    monkeypatch.setenv("REDSTRING_DB", str(tmp_path / ".redstring" / "redstring.db"))
    code = cli.main(["ask", "Polling?", "--profile", "v0.2", "--set", "evidence_first=false", "--json"])
    out = json.loads(capsys.readouterr().out)
    assert code == 0 and out["profile"] == "v0.2" and out["settings"]["evidence_first"] is False
    assert cli.main(["ask", "Polling?", "--set", "nope=1"]) != 0
    assert cli.main(["ask", "Polling?", "--set", "noequals"]) != 0


@pytest.mark.parametrize("fixed", [True, False])
def test_cite_guard_reasks_once(calls, tmp_path, monkeypatch, fixed):  # noqa: F811
    """v0.2: an answer with no valid citation is re-asked once with a reminder; still uncited -> uncited=True.
    v0.1 and label mode never re-ask."""
    from types import SimpleNamespace
    sent = []

    def client(provider):
        def create(model, messages, **kw):
            sent.append(messages)
            if messages[0]["content"].startswith("You turn a question"):
                text = json.dumps({"latest": False, "sub_queries": [{"query": "polling", "entities": [],
                                                                     "sources": [], "dates": []}]})
            elif messages[-1]["content"] == ask_mod.CITE_REMINDER:
                text = "Evidence:\n[1] x\nAnswer:\nPolling is 60 seconds" + (" [1]." if fixed else ".")
            else:
                text = "Evidence:\n[1] x\nAnswer:\nPolling is 60 seconds."
            return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=text))],
                                   usage=SimpleNamespace(model_dump=lambda: {"prompt_tokens": 1, "completion_tokens": 1}),
                                   model=model)
        return SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))

    monkeypatch.setattr(llm, "_client", client)
    rs = Redstring(tmp_path)
    rs.index()
    a = rs.ask("What is the polling interval?", profile="v0.2")
    reminders = [m for m in sent if m[-1]["content"] == ask_mod.CITE_REMINDER]
    assert len(reminders) == 1 and reminders[0][-2]["role"] == "assistant"
    assert a.guard["fired"] and a.guard["cited_after"] is fixed and a.uncited is (not fixed)
    assert "guard" in a.usage and a.to_dict()["uncited"] is (not fixed)
    assert ("[1]" in a.text) is fixed
    sent.clear()
    b = rs.ask("What is the polling interval?", profile="v0.1")
    c = rs.ask("What is the polling interval?", profile="v0.2", style="label")
    assert not [m for m in sent if m[-1]["content"] == ask_mod.CITE_REMINDER]
    assert b.guard is None and c.guard is None and not b.uncited and not c.uncited
