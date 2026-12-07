"""Phase 5 Part 2 Step 6: judge scoring helpers (no network)."""
import pytest

from research import judge6


def test_kappa_known_values():
    c, i = "correct", "incorrect"
    assert judge6.kappa([(c, c), (i, i)] * 5) == 1.0
    # 2x2 table a=20 b=5 c=10 d=15: po=0.7, pe=0.5 -> 0.4
    pairs = [(c, c)] * 20 + [(c, i)] * 5 + [(i, c)] * 10 + [(i, i)] * 15
    assert judge6.kappa(pairs) == pytest.approx(0.4)
    assert judge6.kappa([(c, c)] * 3) == 1.0 and judge6.kappa([]) is None
    lo, hi = judge6.kappa_ci([[p] for p in pairs], n=500)
    assert lo < 0.4 < hi


def test_parse_reply_keeps_only_valid_labels():
    text = '```json\n{"j": [{"i": 1, "label": "Correct"}, {"i": 3, "label": "maybe"}, {"i": 9, "label": "correct"}]}\n```'
    assert judge6.parse_reply(text, 3) == ["correct", None, None]
    assert judge6.parse_reply("no json here", 2) == [None, None]


def test_parse_labels_is_verbatim_and_strict():
    items = [{"item": 1, "claim_index": 7, "subject": "A", "relation": "country", "object": "B"}]
    md = "## 1. A — country — B\n\n- Label: incorrect\n- Note: borderline: implied only\n"
    (r,) = judge6.parse_labels(md, items)
    assert (r["label"], r["claim_index"], r["borderline"]) == ("incorrect", 7, True)
    with pytest.raises(ValueError):
        judge6.parse_labels(md.replace("A — country", "A — capital"), items)
    with pytest.raises(ValueError):
        judge6.parse_labels(md.replace("incorrect", "maybe"), items)


def test_spend_cost_and_cap(tmp_path, monkeypatch):
    monkeypatch.setattr(judge6, "SPEND", tmp_path / "spend.json")
    assert judge6.call_cost({"cost": 0.002, "prompt_tokens": 10}) == 0.002
    assert judge6.call_cost({"prompt_tokens": 1_000_000, "completion_tokens": 1_000_000}) == pytest.approx(0.44)
    judge6.add_spend({"cost": 0.5})
    judge6.add_spend(None)
    assert judge6.spent() == 0.5
    assert judge6.PARAMS["extra_body"]["provider"] == {"order": [judge6.ROUTE], "allow_fallbacks": False}
