"""Named answer settings. "v0.5", the default since 0.5.0, is v0.1 with hybrid (vector + BM25) ranking
(docs/v0.5.0_design.md, results in docs/v0.5.0_results.md). "v0.1" is the v0.1.0 behaviour, byte for byte
(tests/test_profiles.py), and stays selectable. "v0.2" turns on the Phase 5 fixes (docs/phase5_design.md). Each key
can be overridden on its own."""

PROFILES = {
    "v0.1": {
        "decompose_prompt": "docs-v1",   # docs-v2 adds a "latest" flag for latest/current questions
        "recency_boost": 0.0,            # added to cosine similarity in the sub-query ranking, latest questions only
        "context_order": "rank",         # "by_document": merge a document's chunks, documents oldest first
        "answer_prompt": "v1",           # v2: status, date and number rules
        "evidence_first": False,         # the model lists the relevant passages, then answers from them
        "temporal_note": False,          # a computed line stating passage dates vs the question's dates
        "verify_citations": False,       # local check of each cited sentence: re-cite when a passage has its numbers,
                                         # dates and quotes; the rest reported in --json
        "mark_unsupported": False,       # also append [unsupported] to those sentences in the shown answer
        "cite_guard": False,             # an answer with no valid citation is re-asked once with a reminder
        "scope_check": False,            # Part 2 Step 1: claims vs the dates of their evidence; "report" | "repair" |
                                         # "repair-noretag" (redstring.scope)
        "conflict_check": False,         # Part 2 Step 2: report-only disagreements between passages; "report"
        "grade_evidence": False,         # Part 2 Step 3: rule-based sufficient / weak / missing, in --json only
        "retrieval": "vector",           # "hybrid": vector + BM25 (FTS5) by reciprocal rank fusion (v0.5.0 design A1)
    },
    "v0.2": {
        "decompose_prompt": "docs-v2",
        "recency_boost": 0.05,
        "context_order": "by_document",
        "answer_prompt": "v2",
        "evidence_first": True,
        "temporal_note": True,
        "verify_citations": True,
        "mark_unsupported": False,
        "cite_guard": True,
        "scope_check": False,  # off: Step 1 fix pass failed its precision criterion (docs/phase5_part2_step1_results.md)
        "conflict_check": False,  # Step 2: off until K1, K1b, K2, K3 pass (docs/phase5_part2_steps23_design.md)
        "grade_evidence": False,  # Step 3 dropped: failed the 10.5 keep rule (docs/phase5_part2_step3_results.md)
        "retrieval": "vector",
    },
}
PROFILES["v0.5"] = {**PROFILES["v0.1"], "retrieval": "hybrid"}  # v0.1 + hybrid ranking (docs/v0.5.0_design.md)
DEFAULT = "v0.5"  # 0.5.0: all four pre-set rules passed (docs/v0.5.0_results.md)
# what applies in label (benchmark) mode: retrieval and context layout only; the label prompt is frozen
LABEL_KEYS = ("decompose_prompt", "recency_boost", "context_order", "retrieval")


def settings(profile: str = DEFAULT, **overrides) -> dict:
    if profile not in PROFILES:
        raise ValueError(f"profile must be one of {', '.join(PROFILES)}")
    unknown = set(overrides) - set(PROFILES[profile])
    if unknown:
        raise ValueError(f"unknown setting(s) {sorted(unknown)}; known: {sorted(PROFILES[profile])}")
    return {**PROFILES[profile], **overrides}


def parse_value(v: str):
    """CLI --set values: true/false, numbers, else the string."""
    low = v.lower()
    if low in ("true", "false"):
        return low == "true"
    try:
        return float(v) if "." in v else int(v)
    except ValueError:
        return v
