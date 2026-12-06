"""redstring command line: argument parsing and printing only; the work is done by redstring.api.Redstring."""
import argparse
import json
import sys
from pathlib import Path

import openai

from redstring import __version__, llm
from redstring.api import Redstring


def _progress(done: int, total: int):
    print(f"\r  embedded {done:,}/{total:,} chunks", end="" if done < total else "\n", file=sys.stderr, flush=True)


def cmd_index(a) -> int:
    rs = Redstring(a.folder, db=a.db)
    print(f"Indexing {Path(a.folder).resolve()} -> {rs.db_path}", file=sys.stderr)
    r = rs.index(progress=None if a.quiet else _progress)
    for path, why in r.skipped:
        print(f"  skipped {path}: {why}", file=sys.stderr)
    for w in r.warnings:
        print(f"  warning {w}", file=sys.stderr)
    print(f"{len(r.added)} added, {len(r.updated)} updated, {len(r.removed)} removed, {r.unchanged} unchanged, "
          f"{len(r.skipped)} skipped; {r.chunks:,} chunks in the index")
    return 0


def cmd_ask(a) -> int:
    rs = Redstring(db=a.db) if a.db else Redstring()
    provider, model = llm.resolve(a.provider, a.model)
    print(f"Using {provider} ({model})", file=sys.stderr)
    ans = rs.ask(a.question, style=a.style, provider=provider, model=model, budget=a.budget)
    if a.json:
        print(json.dumps(ans.to_dict(), indent=1))
        return 0
    if a.show_context:
        print("Context sent:\n" + "\n\n".join(ans.context) + "\n" + "-" * 40)
    if ans.sub_queries and a.verbose:
        for s in ans.sub_queries:
            print(f"  sub-query: {s.get('query')!r} sources={s.get('sources')} dates={s.get('dates')}", file=sys.stderr)
    print(ans.text)
    if ans.citations:
        print("\nSources:" if ans.style == "answer" else "\nContext:")
        for c in ans.citations:
            meta = " | ".join(x for x in (c.title, c.source, (c.date or "")[:10]) if x)
            print(f"[{c.n}] {c.path}:{c.line_start}-{c.line_end}" + (f"  {meta}" if meta else ""))
    if ans.invalid_citations:
        print(f"(the answer cites {ans.invalid_citations}, which are not in the context)")
    cost = f", ${ans.cost_usd:.4f}" if ans.cost_usd is not None else ""
    print(f"({ans.provider} {ans.model}, {'cached' if ans.cached else '2 calls'}{cost})", file=sys.stderr)
    return 0


def cmd_inspect(a) -> int:
    rs = Redstring(db=a.db) if a.db else Redstring()
    if a.what == "stats":
        s = rs.stats()
        if a.json:
            print(json.dumps(s, indent=1))
            return 0
        n = s["documents"]
        print(f"store      {s['store']} ({s['bytes'] / 1e6:.1f} MB)\ndocuments  {n:,}\nchunks     {s['chunks']:,}\n"
              f"words      {s['words']:,}")
        for f, origins in s["metadata"].items():
            have = n - origins.get("none", 0)
            print(f"{f:<10} {have} of {n}" + (" (" + ", ".join(f"{k} {v}" for k, v in origins.items() if k != "none")
                                              + ")" if have else ""))
        print(f"dates      {' to '.join(s['date_range']) if s['date_range'] else '-'}")
        top = list(s["sources"].items())[:10]
        print(f"sources    {len(s['sources'])}" + (": " + ", ".join(f"{k} ({v})" for k, v in top) if top else "")
              + (", ..." if len(s["sources"]) > 10 else ""))
        print(f"entities   {s['entities']:,}\nclaims     {s['claims']:,} ({s['extracted_documents']} documents extracted)\n"
              f"cache      {s['cache_replies']:,} model replies in {rs.cache_dir}")
    elif a.what == "docs":
        docs = rs.documents()
        if a.json:
            print(json.dumps(docs, indent=1))
            return 0
        for d in docs:
            print(f"{d['path']}  [{d['chunks']} chunks]  title={d['title']!r} source={d['source']!r} date={d['date']!r}")
    elif a.what == "chunks":
        if not a.file:
            print("usage: redstring inspect chunks <file>", file=sys.stderr)
            return 2
        cs = rs.chunks(a.file.replace("\\", "/"))
        if not cs:
            print(f"No document {a.file!r} in the index (paths are relative to the indexed folder)", file=sys.stderr)
            return 1
        if a.json:
            print(json.dumps(cs, indent=1))
            return 0
        for c in cs:
            print(f"#{c['ord']} lines {c['line_start']}-{c['line_end']}: {c['text'][:100]}...")
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="redstring", description="Ask questions across your own documents, with citations.")
    p.add_argument("--version", action="version", version=f"redstring {__version__}")
    sub = p.add_subparsers(dest="cmd", required=True)
    db_help = "index database (default: <folder>/.redstring/redstring.db, found from the current folder upwards)"

    s = sub.add_parser("index", help="index a folder of .md / .txt files (local, free, no API calls)")
    s.add_argument("folder")
    s.add_argument("--db", help=db_help)
    s.add_argument("--quiet", action="store_true")
    s.set_defaults(fn=cmd_index)

    s = sub.add_parser("ask", help="ask a question; answer with citations (2 LLM calls, cached)")
    s.add_argument("question")
    s.add_argument("--style", choices=["answer", "label"], default="answer",
                   help="answer: prose with citations; label: short benchmark answer")
    s.add_argument("--provider", choices=["wandb", "groq", "openrouter", "custom"],
                   help="default: REDSTRING_PROVIDER, else the first of W&B, Groq, OpenRouter whose key is set")
    s.add_argument("--model", help="default: REDSTRING_MODEL, else openai/gpt-oss-120b")
    s.add_argument("--budget", type=int, default=2000, help="context tokens (default 2000)")
    s.add_argument("--json", action="store_true")
    s.add_argument("--show-context", action="store_true", help="print the passages sent to the model")
    s.add_argument("-v", "--verbose", action="store_true", help="print the sub-queries")
    s.add_argument("--db", help=db_help)
    s.set_defaults(fn=cmd_ask)

    s = sub.add_parser("inspect", help="documents, chunks and stats of the index")
    s.add_argument("what", nargs="?", default="stats", choices=["stats", "docs", "chunks"])
    s.add_argument("file", nargs="?", help="for `inspect chunks`: path relative to the indexed folder")
    s.add_argument("--db", help=db_help)
    s.add_argument("--json", action="store_true")
    s.set_defaults(fn=cmd_inspect)

    a = p.parse_args(argv)
    try:
        return a.fn(a)
    except (FileNotFoundError, NotADirectoryError, ValueError, RuntimeError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    except openai.OpenAIError as e:  # message and status only; keys are never part of it
        print(f"error from the LLM provider: {type(e).__name__}: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
