"""research.nonnews_passages: the owner's writing aid (seeded random passages; no index, no search)."""
from research.nonnews import collapse
from research.nonnews_passages import N_SPARES, has_term, passages, pick, render

PROSE = ("The committee met on a cold morning to review the plan. Members asked how the new rules would change the "
         "daily work of the staff and whether the timeline was realistic. Several people noted that the budget had "
         "not been discussed in detail. The chair agreed to circulate a short summary before the next meeting so that "
         "everyone could prepare their questions. It was also agreed that the draft would be shared with the wider "
         "team for comment.")
TERM = PROSE.replace("the plan.", "the plan for release 4.2.")
JUNK = ("| col | col |\n|---|---|\n| 1 | 2 |\n\nContents\nIntroduction ........ 1\nMethods ........ 4\n\n"
        "[1] Smith, J. et al. A study of things. Proceedings of a meeting, pp. 1-10, 2020.\n\n"
        "Copyright (c) 2020 IETF Trust and the persons identified as the document authors. All rights reserved. "
        "This document is subject to BCP 78 and the IETF Trust's Legal Provisions relating to IETF Documents in effect "
        "on the date of publication of this document. Please review these documents carefully.\n")


def test_only_prose_windows_of_60_to_120_words():
    got = passages(JUNK + "\n" + PROSE + "\n")
    assert got and all(60 <= len(p.split()) <= 120 and p in collapse(PROSE) for p in got)
    assert passages(JUNK) == []
    assert has_term(TERM) and not has_term(PROSE)


def test_pick_is_seeded_with_different_files_and_term_passages_for_exact_term(tmp_path):
    for i in range(20):
        (tmp_path / f"f{i:02d}.md").write_text((TERM if i % 2 else PROSE) + "\n", encoding="utf-8")
    (tmp_path / "junk.md").write_text(JUNK, encoding="utf-8")
    slots, names = pick(tmp_path, seed=1)
    assert pick(tmp_path, seed=1) == (slots, names) and len(names) == 21
    filled = [s for s in slots if "file" in s]
    assert len(filled) == 11 + N_SPARES and len({s["file"] for s in filled}) == len(filled)
    assert "junk.md" not in {s["file"] for s in filled}
    assert all(has_term(s["passage"]) for s in slots if s["group"] == "exact_term")
    text = render(slots, names)
    assert "  junk.md" in text and text.count("\nQ:\n") == 12 + N_SPARES and "N10  named_document" in text
