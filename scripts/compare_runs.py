"""Paired comparison of two Phase 1 result files on the same questions: accuracy, discordant pairs, exact McNemar p,
changed labels, and USD cost of each run at W&B list prices.
python scripts/compare_runs.py results/dev_groq_closed_book_t0_n200.json results/dev_wandb_closed_book_t0_n200.json"""
import json
import sys
from math import comb

from redstring.evaluate import normalize

PRICE = {"openai/gpt-oss-120b": (0.15, 0.60), "openai/gpt-oss-20b": (0.05, 0.20)}  # W&B USD / 1M tokens, 2026-12-04


def mcnemar_p(b: int, c: int) -> float:
    """Exact two-sided McNemar: binomial(b + c, 0.5) on the discordant pairs."""
    n = b + c
    return min(1.0, 2 * sum(comb(n, i) for i in range(min(b, c) + 1)) / 2 ** n) if n else 1.0


def load(path):
    d = json.load(open(path, encoding="utf-8"))
    return d["meta"], {r["id"]: r for r in d["rows"]}


def correct(r) -> bool:
    return r["pred"] is not None and normalize(r["pred"]) == normalize(r["gold"])


def label(r) -> str:
    return normalize(r["pred"]) if r["pred"] is not None else "<unparsed>"


def main(a_path, b_path):
    (ma, a), (mb, b) = load(a_path), load(b_path)
    if a.keys() != b.keys():
        raise SystemExit("Files cover different questions")
    ids = sorted(a)
    only_a = sum(correct(a[i]) and not correct(b[i]) for i in ids)
    only_b = sum(correct(b[i]) and not correct(a[i]) for i in ids)
    print(f"A {ma['provider']} {ma['label']}: {sum(correct(a[i]) for i in ids) / len(ids):.1%}   "
          f"B {mb['provider']} {mb['label']}: {sum(correct(b[i]) for i in ids) / len(ids):.1%}   n={len(ids)}")
    print(f"right only in A {only_a}, only in B {only_b}, McNemar p = {mcnemar_p(only_a, only_b):.3g}, "
          f"labels changed {sum(label(a[i]) != label(b[i]) for i in ids)}")
    for m, rows in ((ma, a), (mb, b)):
        if m["model"] in PRICE:
            pin, pout = PRICE[m["model"]]
            p, c = sum(r["prompt_tokens"] for r in rows.values()), sum(r.get("completion_tokens", r["tokens"] - r["prompt_tokens"]) for r in rows.values())
            print(f"{m['provider']} {m['label']}: {p:,} prompt + {c:,} completion tokens = ${(p * pin + c * pout) / 1e6:.4f} at W&B prices")


if __name__ == "__main__":
    assert mcnemar_p(54, 13) < 1e-4 and abs(mcnemar_p(14, 14) - 1) < 1e-9  # matches docs/phase1_baseline.md
    main(*sys.argv[1:3])
