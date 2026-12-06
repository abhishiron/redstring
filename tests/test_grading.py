"""Blind A/B grading: pairs hide which run wrote which answer; unblind joins the grades back."""
import json

import pytest

from research import grading


def _row(i, text):
    return {"id": i, "answer": text, "citations": [{"n": 1, "path": "a.md", "lines": [1, 2]}],
            "context": ["[1] a.md:1-2\nfact", "[2] b.md:1-1\nother"]}


def test_pairs_are_blind_and_unblind_restores(tmp_path):
    qs = [{"id": i, "question": f"q{i}", "expected": "e", "evidence": ["01 L1"]} for i in range(1, 7)]
    a = {i: _row(i, f"ANSWER-A {i} [1].") for i in range(1, 7)}
    b = {i: _row(i, f"ANSWER-B {i} [1].") for i in range(1, 7)}
    grading.build(qs, a, b, "runA", "runB", tmp_path, seed=3)
    md = (tmp_path / "pairs.md").read_text(encoding="utf-8")
    assert "runA" not in md and "runB" not in md and "fact" in md and "other" not in md  # only cited passages
    key = json.loads((tmp_path / "key.json").read_text(encoding="utf-8"))["pairs"]
    assert {p["X"] for p in key.values()} == {"runA", "runB"}  # both orders occur
    full = {"factual": 4, "evidence": 3, "completeness": 2, "calibration": 1}
    low = {"factual": 1, "evidence": 1, "completeness": 0, "calibration": 0}
    grades = []
    for i, p in key.items():  # grade runA answers 10 and runB answers 2, prefer runA
        x_a = p["X"] == "runA"
        grades.append({"pair": int(i), "X": full if x_a else low, "Y": low if x_a else full,
                       "preference": "X" if x_a else "Y"})
    (tmp_path / "grades.json").write_text(json.dumps(grades), encoding="utf-8")
    out = grading.unblind(tmp_path)
    assert out["runs"]["runA"] == {"mean": 10.0, "pass": 6, "n": 6} and out["runs"]["runB"]["pass"] == 0
    assert out["preference"] == {"runA": 6, "runB": 0, "tie": 0}


def test_score_validates():
    with pytest.raises(ValueError):
        grading.score({"factual": 5, "evidence": 0, "completeness": 0, "calibration": 0})
