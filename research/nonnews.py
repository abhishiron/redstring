"""v0.5.0 non-news set (docs/v0.5.0_design.md D6): the question-file checker, the quote rule, the freeze guard.

python -m research.nonnews check [questions.json]   structure, files and quotes; prints the SHA-256 to record

The checker reads only the files and their extracted text (redstring.ingest.file_text, as indexing does). It never
indexes, searches, ranks or answers anything.
"""
import csv
import hashlib
import json
import subprocess
import sys
from pathlib import Path

from redstring.answer import is_refusal
from redstring.ingest import file_text, split_front_matter
from redstring.loaders import EXTRAS

ROOT = Path("research/eval_sets/nonnews")
CORPUS, QUESTIONS, SOURCES = ROOT / "corpus", ROOT / "questions.json", ROOT / "SOURCES.csv"
DESIGN = Path("docs/v0.5.0_design.md")
# 12 questions (owner, 2026-12-24, before any run; was 30): a sanity check, not evidence of an improvement
GROUPS = [("exact_term", 4), ("paraphrase", 5), ("named_document", 2), ("unanswerable", 1)]
NAMED_BY_FILE_ONLY = 1
MAX_QUOTE_WORDS = 20  # chunks overlap by 20 words: a longer quote could be split across two chunks


def require_corpus(corpus: Path = CORPUS, sources: Path = SOURCES) -> None:
    """Stop with a clear message unless every file in SOURCES.csv is in `corpus`, matched by SHA-256 (names may be
    withheld there). The files are not in the repository: their licences do not all allow redistribution."""
    want = {r["sha256"] for r in csv.DictReader(open(sources, encoding="utf-8"))}
    files = [p for p in corpus.iterdir() if p.is_file()] if corpus.is_dir() else []
    have = {hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
    if missing := want - have:
        raise SystemExit(f"non-news corpus: {len(missing)} of {len(want)} files missing or changed in {corpus}. The "
                         f"files are not in the repository (licences); put your local copy there. Titles, links and "
                         f"SHA-256: {sources}")


def collapse(s: str) -> str:
    return " ".join(s.split())


def extracted_text(path: Path) -> str:
    """The text Redstring chunks for this file: PDF / DOCX extraction, or the file without front matter."""
    raw = path.read_bytes()
    text = file_text(path, raw)[0]
    return text if path.suffix.lower() in EXTRAS else text[split_front_matter(text)[1]:]


def quote_in_context(quote: str, passages: list[str]) -> bool:
    """The D6 measure: the quote, whitespace-collapsed and case-folded, inside one passage sent to the answer call."""
    q = collapse(quote).casefold()
    return any(q in collapse(p).casefold() for p in passages)


def reached(question: dict, passages: list[str]) -> bool | None:
    """Every gold quote in the context; None for unanswerable."""
    if not question["gold"]:
        return None
    return all(quote_in_context(g["quote"], passages) for g in question["gold"])


def check(questions: object, corpus: Path = CORPUS) -> list[str]:
    """Every problem found, as text; empty = the file passes."""
    errs: list[str] = []
    if not isinstance(questions, list):
        return [f"the file must hold a JSON list of {sum(k for _, k in GROUPS)} questions"]
    want = [(f"N{n:02d}", g) for n, g in enumerate((g for g, k in GROUPS for _ in range(k)), start=1)]
    if len(questions) != len(want):
        errs.append(f"{len(questions)} questions, expected {len(want)}")
    texts: dict[str, str] = {}
    named_by_file = 0
    for q, (qid, group) in zip(questions, want):
        if not isinstance(q, dict):
            errs.append(f"{qid}: not an object")
            continue
        where = q.get("id", qid)
        if q.get("id") != qid or q.get("group") != group:
            errs.append(f"{where}: expected id {qid} in group {group}, got {q.get('id')!r} / {q.get('group')!r}")
        if not isinstance(q.get("question"), str) or not q["question"].strip():
            errs.append(f"{where}: empty question")
        if not isinstance(q.get("answer"), str) or not q["answer"].strip():
            errs.append(f"{where}: empty answer")
        acc = q.get("accepted")
        if not isinstance(acc, list) or not all(isinstance(a, str) and a.strip() for a in acc):
            errs.append(f"{where}: accepted must be a list of non-empty strings")
        gold = q.get("gold")
        if not isinstance(gold, list):
            errs.append(f"{where}: gold must be a list")
            continue
        if group == "named_document":
            if not isinstance(q.get("by_file_name_only"), bool):
                errs.append(f"{where}: by_file_name_only must be true or false")
            named_by_file += q.get("by_file_name_only") is True
        if group == "unanswerable":
            if gold:
                errs.append(f"{where}: an unanswerable question has no gold")
            if isinstance(q.get("answer"), str) and not is_refusal(q["answer"]):
                errs.append(f"{where}: an unanswerable question's answer is \"Insufficient information.\"")
            continue
        if len(gold) != 1:
            errs.append(f"{where}: {len(gold)} gold entries, expected 1")
        if isinstance(q.get("answer"), str) and q["answer"].strip() and is_refusal(q["answer"]):
            errs.append(f"{where}: an answerable question cannot have \"Insufficient information.\" as its answer")
        for k, g in enumerate(gold, start=1):
            if not isinstance(g, dict):
                errs.append(f"{where} gold {k}: not an object")
                continue
            name, quote = g.get("file"), g.get("quote")
            if not isinstance(name, str) or not name or Path(name).name != name or not (corpus / name).is_file():
                errs.append(f"{where} gold {k}: no file {name!r} in {corpus}")
                continue
            if not isinstance(quote, str) or not quote.strip():
                errs.append(f"{where} gold {k}: empty quote")
                continue
            words = len(quote.split())
            if words > MAX_QUOTE_WORDS:
                errs.append(f"{where} gold {k}: quote has {words} words, at most {MAX_QUOTE_WORDS}")
            if name not in texts:
                texts[name] = collapse(extracted_text(corpus / name))
            if collapse(quote) not in texts[name]:
                errs.append(f"{where} gold {k}: quote not found in the extracted text of {name} (exact, whitespace "
                            f"runs collapsed)")
    if named_by_file != NAMED_BY_FILE_ONLY:
        errs.append(f"{named_by_file} named-document questions have by_file_name_only true, "
                    f"expected {NAMED_BY_FILE_ONLY}")
    return errs


def sha256(path: Path = QUESTIONS) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def frozen(path: Path = QUESTIONS, design: Path = DESIGN) -> str:
    """The guard before any retrieval on the non-news folder: the question file passes the checker, is committed with
    no local changes, and its SHA-256 is recorded in the design document. Returns the hash; raises otherwise."""
    errs = check(json.loads(path.read_text(encoding="utf-8")))
    if errs:
        raise SystemExit(f"{path} does not pass the checker ({len(errs)} problems); "
                         "run: python -m research.nonnews check")
    tracked = subprocess.run(["git", "ls-files", "--error-unmatch", str(path)], capture_output=True).returncode == 0
    clean = subprocess.run(["git", "diff", "--quiet", "HEAD", "--", str(path)]).returncode == 0
    if not (tracked and clean):
        raise SystemExit(f"{path} is not committed as it is now; commit it before any non-news run")
    h = sha256(path)
    if h not in design.read_text(encoding="utf-8"):
        raise SystemExit(f"SHA-256 {h} of {path} is not recorded in {design}; record it before any non-news run")
    return h


def main(argv: list[str]) -> int:
    if not argv or argv[0] != "check":
        print(__doc__)
        return 2
    path = Path(argv[1]) if len(argv) > 1 else QUESTIONS
    require_corpus()
    errs = check(json.loads(path.read_text(encoding="utf-8")))
    for e in errs:
        print(e)
    if errs:
        print(f"FAILED: {len(errs)} problem{'s' if len(errs) > 1 else ''} in {path}")
        return 1
    print(f"OK: {path} passes. SHA-256 {sha256(path)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
