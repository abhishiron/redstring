"""Writing aid for the owner's 12 non-news questions (docs/v0.5.0_design.md D7): my_questions.txt.

python -m research.nonnews_passages [--force]

Seeded random sampling only: no index, no search, no ranking, no suggested questions, answers or quotes. 11 different
files for the 11 answerable slots plus 6 spares, one random passage of 60-120 words of prose from each, read from the
text as Redstring extracts it (the checker's research.nonnews.extracted_text). Exact-term slots draw only from
passages that contain a code, number or acronym. The unanswerable slot lists the 40 file names.
"""
import random
import re
import sys
import textwrap
from pathlib import Path

from research.nonnews import CORPUS, GROUPS, collapse, extracted_text, require_corpus

SEED = 20261225
OUT = Path("my_questions.txt")
MIN_WORDS, MAX_WORDS, N_SPARES = 60, 120, 6
REMINDER = {
    "exact_term": "the question uses an exact code, section number, number, acronym or product name from the passage",
    "paraphrase": "the question shares few words with the passage (ask it in your own words)",
    "named_document": "the question names the document by its title or file name",
    "unanswerable": "no file answers it; A must be \"Insufficient information.\"; Also accept and Quote stay empty",
}
# a line that is not prose: tables (column gaps), contents (dot leaders), lists, headings, code, mostly digits
_BAD_LINE = re.compile(r"\S {3,}\S|\.{4,}|^\s*(\||[-*+•]\s|#|```|>)|^[\W\d_]*$")
_BOILERPLATE = re.compile(
    r"copyright|all rights reserved|licen[cs]e|creative commons|ietf trust|bcp 78|warrant|liabilit|status of this "
    r"memo|et al\.|doi|https?:|www\.|isbn|retrieved|proceedings|arxiv|\bpp\.|\bvol\.|\[\d+\]|commencement|this "
    r"instrument|hereby|pursuant to|legislation act|index terms|keywords|\]\(|`|\||\*\*|__", re.I)
# PDF line-break hyphenation left in the extracted text ("captur-ing", "distribu-tions")
_SPLIT_WORD = re.compile(r"\w- [a-z]|[a-z]-(ing|ings|tion|tions|sion|sions|ment|ments|ness|ity|ities|ric|tency|"
                         r"ency|ance|ence|ed|ly|al|ous|ive|ible|able|ical|ure|ures|ize|ized|ise|ised)\b")
_TERM = re.compile(r"\d|\b[A-Z]{2,}")  # a number (also inside a code like 4.2.1) or an acronym
_EN = {"the", "of", "and", "to", "in", "is", "that", "for", "are", "be", "as", "by", "with", "on", "this", "it", "or",
       "an", "which", "from", "can", "not", "was", "were", "has", "have"}
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?=[A-Z])")


def prose_runs(text: str) -> list[str]:
    """Runs of consecutive prose lines; blank and non-prose lines separate them."""
    runs, cur = [], []
    for line in text.splitlines():
        s = line.strip()
        bad = (not s or _BAD_LINE.search(line) or sum(c.isdigit() for c in s) > 0.3 * len(s)
               or (len(s) < 30 and s[-1] not in ".!?,;:)"))
        if bad:
            if cur:
                runs.append(collapse(" ".join(cur)))
            cur = []
        else:
            cur.append(s)
    if cur:
        runs.append(collapse(" ".join(cur)))
    return runs


def is_prose(p: str) -> bool:
    words = p.split()
    sentences = _SENTENCE_END.split(p)
    chars = [c for c in p if not c.isspace()]
    return (MIN_WORDS <= len(words) <= MAX_WORDS and p[0].isupper() and p[-1] in ".!?" and len(sentences) >= 2
            and all(4 <= len(s.split()) <= 45 for s in sentences)
            and sum(c.isalpha() for c in chars) >= 0.75 * len(chars)
            and sum(w.lower() in _EN for w in words) >= 0.15 * len(words)  # English
            and all(ord(c) < 0x250 or 0x2010 <= ord(c) <= 0x2027 for c in p)  # no math or other scripts
            and not re.search(r"\s[.,;:)]", p)  # a reference lost in extraction: "Defined in ."
            and not _BOILERPLATE.search(p) and not _SPLIT_WORD.search(p))


def passages(text: str) -> list[str]:
    """Every whole-sentence window of 60-120 words inside one prose run that passes is_prose."""
    out = []
    for run in prose_runs(text):
        sentences = _SENTENCE_END.split(run)
        for i in range(len(sentences)):
            for j in range(i + 2, len(sentences) + 1):
                p = " ".join(sentences[i:j])
                if len(p.split()) > MAX_WORDS:
                    break
                if is_prose(p):
                    out.append(p)
    return out


def has_term(p: str) -> bool:
    return bool(_TERM.search(p))


def pick(corpus: Path = CORPUS, seed: int = SEED) -> tuple[list[dict], list[str]]:
    """The 11 answerable slots and 6 spares (one file each, all different), and the 40 file names."""
    rng = random.Random(seed)
    names = sorted(p.name for p in corpus.iterdir() if p.is_file())
    rng.shuffle(names)
    slots, n = [], 0
    for group, k in GROUPS:
        for j in range(k):
            n += 1
            slots.append({"id": f"N{n:02d}", "group": group, "by_file_name_only": group == "named_document" and j < 1})
    slots += [{"id": f"S{i}", "group": "spare"} for i in range(1, N_SPARES + 1)]
    found: dict[str, list[str]] = {}
    remaining = list(names)
    for slot in slots:
        if slot["group"] == "unanswerable":
            continue
        for name in remaining:
            if name not in found:
                found[name] = passages(extracted_text(corpus / name))
            usable = [p for p in found[name] if has_term(p)] if slot["group"] == "exact_term" else found[name]
            if usable:
                slot["file"], slot["passage"] = name, rng.choice(usable)
                remaining.remove(name)
                break
        else:
            raise SystemExit(f"no file left with a usable passage for {slot['id']}")
    return slots, sorted(names)


def render(slots: list[dict], names: list[str]) -> str:
    out = ["Non-news questions for v0.5.0 (docs/v0.5.0_design.md D7). Fill in Q, A, Also accept and Quote.",
           "",
           "- Quote: copied exactly from the passage shown, at most 20 words.",
           "- Also accept: other answers to count as correct, separated by |  (leave empty if none).",
           "- A spare can replace a slot whose passage is hard to ask about: fill in the spare and write the slot id",
           "  after \"Replaces:\". A spare that replaces an exact-term slot must contain a code, number or acronym.",
           f"- Passages: seeded random sample (research/nonnews_passages.py, seed {SEED}); nothing was searched or",
           "  ranked.", ""]
    for s in slots:
        out.append("=" * 100)
        if s["group"] == "spare":
            out.append(f"{s['id']}  spare  (contains a code, number or acronym: {'yes' if has_term(s['passage']) else 'no'})")
            out.append("Replaces:")
        else:
            reminder = REMINDER[s["group"]]
            if s.get("by_file_name_only"):
                reminder = "the question names the document by its file name only"
            out.append(f"{s['id']}  {s['group']}")
            out.append(f"Group: {reminder}")
        if s["group"] == "unanswerable":
            out.append("Files (none of them should answer the question):")
            out += [f"  {n}" for n in names]
        else:
            out.append(f"File: {s['file']}")
            out.append("Passage:")
            out += textwrap.wrap(s["passage"], 100, initial_indent="  ", subsequent_indent="  ",
                                 break_on_hyphens=False)
        out += ["", "Q:", "A:", "Also accept:", "Quote:", ""]
    return "\n".join(out)


def main(argv: list[str]) -> int:
    if OUT.exists() and OUT.read_text(encoding="utf-8").strip() and "--force" not in argv:
        raise SystemExit(f"{OUT} is not empty; pass --force to overwrite it")
    require_corpus()
    OUT.write_text(render(*pick()), encoding="utf-8")
    print(f"wrote {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
