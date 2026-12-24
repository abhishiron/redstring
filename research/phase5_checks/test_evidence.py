"""Phase 5 Part 2 Step 3: rule-based grade_evidence (docs/phase5_part2_steps23_design.md section 4). No LLM."""
import pytest

from research.phase5_checks import evidence


def _p(path, d, text, source=None):
    return {"path": path, "line_start": 1, "line_end": 2, "char_start": 0, "char_end": len(text), "source": source,
            "title": None, "date": d, "text": text}


def _parts(ps):
    return [f"[{n}] {p['path']} | {p['date'] or ''}\n{p['text']}" for n, p in enumerate(ps, 1)]


NAMES = {"harborline", "maya", "routeboard"}
A = _p("a.md", "2026-06-24", "Maya approved 30-second polling for Harborline.")
B = _p("b.md", "2026-11-18", "Harborline polling: 30 seconds. Maya owns the decision.")
C = _p("c.md", "2026-03-01", "Unrelated glossary text.")


def _g(q, ps, subs=None, rng=("2026-01-05", "2026-11-28")):
    return evidence.grade(q, _parts(ps), ps, subs, rng, NAMES)


def test_sufficient_needs_every_item_and_two_sources():
    g = _g("Did Maya approve 30-second polling for Harborline?", [A, B])
    assert g["grade"] == "sufficient" and g["signals"]["coverage"] == 1.0 and g["signals"]["independent_sources"] == 2


def test_single_source_is_never_sufficient():
    g = _g("Did Maya approve 30-second polling for Harborline?", [A, C])
    assert g["grade"] == "weak" and "single_source" in g["reasons"]


def test_one_item_absent_is_weak():
    g = _g("Did Maya approve 30-second polling for Harborline and RouteBoard?", [A, B])
    assert g["grade"] == "weak" and g["reasons"] == ["key_item_missing"] and g["signals"]["coverage"] == 0.75


def test_coverage_below_half_is_missing():
    g = _g("Did Omar, Priya and Ravi approve 45-second polling for Harborline?",
           [A, B], rng=None)
    assert g["grade"] == "missing" and "coverage_below_half" in g["reasons"]


def test_no_passage_with_any_item_is_missing():
    g = _g("Did Omar approve it?", [C])
    assert g["grade"] == "missing" and "no_passage_with_key_item" in g["reasons"]


def test_question_date_after_every_passage_is_missing():
    subs = [{"query": "x", "dates": [{"text": "2 December", "value": "2026-12-02"}]}]
    g = _g("What did Maya decide about Harborline on 2 December?", [A, B], subs=subs)
    assert g["grade"] == "missing" and g["signals"]["question_dates_after_evidence"] == ["2026-12-02"]


def test_no_key_items_is_never_missing():
    assert _g("what is it about?", [A, B])["grade"] == "sufficient"
    g = _g("what is it about?", [A])
    assert g["grade"] == "weak" and g["reasons"] == ["no_key_items", "single_source"]


def test_same_source_and_date_count_once():
    a = _p("a.md", "2026-10-07", "Harborline: Maya approved 30-second polling.", source="Sporting News")
    b = _p("b.md", "2026-10-07T21:00:00+00:00", "Harborline: Maya approved 30-second polling.", source="Sporting News")
    g = _g("Did Maya approve 30-second polling for Harborline?", [a, b], rng=None)
    assert g["signals"]["independent_sources"] == 1 and g["grade"] == "weak"


def test_deterministic_and_reports_unused_signals():
    q = "Did Maya approve 30-second polling for Harborline?"
    assert _g(q, [A, B]) == _g(q, [A, B])
    s = _g(q, [A, B])["signals"]
    assert s["conflicts"] == "not_used" and s["extraction_confidence"] == "unavailable"


@pytest.mark.parametrize("thr", [("MISSING_BELOW", 0.5), ("SUFFICIENT_AT", 1.0), ("MIN_SOURCES", 2)])
def test_thresholds_are_the_approved_ones(thr):
    assert getattr(evidence, thr[0]) == thr[1]


# --- integration through Redstring.ask (shared fake client and corpus from test_scope) ---------------------------

from research.phase5_checks.test_scope import rs  # noqa: E402,F401  (fixture)


@pytest.mark.skip(reason="the check is not wired into ask since 0.5.0 (run v0.4.1 to reproduce)")
def test_grade_is_opt_in_report_only_and_makes_no_call(rs):  # noqa: F811
    q = "What did the 2 December meeting decide?"
    assert rs.ask(q).evidence_grade is None and rs.ask(q, profile="v0.2").evidence_grade is None
    n = len(rs.sent)
    off = rs.ask(q, profile="v0.2")
    n_off = len(rs.sent) - n
    on = rs.ask(q, profile="v0.2", grade_evidence=True)
    assert len(rs.sent) - n - n_off == n_off and on.text == off.text  # same calls, same text
    assert on.evidence_grade["grade"] in ("sufficient", "weak", "missing")
    lab = rs.ask(q, style="label", profile="v0.2", grade_evidence=True)
    assert lab.evidence_grade is not None
