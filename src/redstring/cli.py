"""redstring command line: argument parsing and printing only; the work is done by redstring.api.Redstring."""
import argparse
import errno
import json
import os
import sys
import webbrowser
from pathlib import Path

import openai

from redstring import __version__, extract_folder, llm, profiles, segment, vector
from redstring.api import Redstring


def _progress(done: int, total: int):
    print(f"\r  embedded {done:,}/{total:,} chunks", end="" if done < total else "\n", file=sys.stderr, flush=True)


def _positive(v: str) -> int:
    n = int(v)
    if n < 1:
        raise argparse.ArgumentTypeError("must be a positive integer")
    return n


MAX_K = 50  # the MCP search tool's limit (tools.K); tests/test_cli_fixes.py checks they agree


def _k(v: str) -> int:
    n = int(v)
    if not 1 <= n <= MAX_K:
        raise argparse.ArgumentTypeError(f"{n} is out of range: use 1 to {MAX_K}")
    return n


def _pipe_closed(e: OSError) -> bool:
    """The reader of stdout went away (redstring search | head). Windows can report EINVAL instead of EPIPE, so an
    EINVAL counts only when stdout itself takes no more bytes (Windows drops the buffer, so flush() would pass)."""
    if isinstance(e, BrokenPipeError):
        return True
    if e.errno != errno.EINVAL or e.filename is not None:
        return False
    try:
        os.write(sys.stdout.fileno(), b"\n")  # an open stdout gets a blank line before the traceback: harmless
    except (OSError, ValueError):
        return True
    return False


def cmd_index(a) -> int:
    folder = Path(a.folder).expanduser()
    if not folder.is_dir():  # before anything is printed or created
        raise NotADirectoryError(f"Folder not found: {folder.resolve()}")
    rs = Redstring(folder, db=a.db, chunker=a.chunker)
    print(f"Indexing {folder.resolve()} -> {rs.db_path}", file=sys.stderr)
    r = rs.index(progress=None if a.quiet else _progress, embed_batch_size=a.embed_batch_size)
    for path, why in r.skipped:
        print(f"  skipped {path}: {why}", file=sys.stderr)
    for w in r.warnings:
        print(f"  warning {w}", file=sys.stderr)
    print(f"{len(r.added)} added, {len(r.updated)} updated, {len(r.removed)} removed, {r.unchanged} unchanged, "
          f"{len(r.skipped)} skipped" + (f", {len(r.ignored)} ignored (.redstringignore)" if r.ignored else "")
          + f"; {r.chunks:,} chunks in the index ({r.chunker})")
    return 0


def cmd_mcp(a) -> int:
    try:
        from redstring import mcp_server
    except ImportError as e:
        if (e.name or "").split(".")[0] != "mcp":
            raise
        print('MCP support is not installed. Run: pip install "redstring-kg[mcp]"', file=sys.stderr)
        return 2
    return mcp_server.serve(db=a.db, folder=a.folder, provider=a.provider, model=a.model, allow_index=a.allow_index,
                            graph_tools=a.graph_tools, profile=a.profile)


def cmd_search(a) -> int:
    """The MCP search tool's own code (tools.Tools.search), so both give the same results. Free: no API key."""
    from redstring.tools import Tools
    r = Tools(Redstring(db=a.db, read_only=True) if a.db else Redstring(read_only=True), profile=a.profile).search(
        a.query, k=a.k)
    if a.json:
        print(r.model_dump_json(indent=1))
        return 0
    if r.note:
        print(f"note: {r.note}", file=sys.stderr)
    for p in r.passages:
        where = (f" p. {p.page_start}" + (f"-{p.page_end}" if p.page_end != p.page_start else "") if p.page_start
                 else f":{p.line_start}-{p.line_end}")
        meta = " | ".join(x for x in (p.title, (p.date or "")[:10]) if x)
        kw = f", keyword rank {p.keyword_rank}" if p.keyword_rank else ""
        text = " ".join(p.text.split())
        print(f"[{p.rank}] {p.doc_id}{where}  (score {p.score:.3f}{kw})" + (f"\n    {meta}" if meta else "")
              + f"\n    {text[:200]}{'...' if len(text) > 200 else ''}\n")
    return 0


def cmd_map(a) -> int:
    """One offline HTML page of how the indexed documents connect. Reads the index only: no API key, no network."""
    rs = Redstring(a.folder, read_only=True) if a.folder else Redstring(read_only=True)
    out = Path(a.out).expanduser()
    try:
        r = rs.map(out, force=a.force)
    except FileExistsError:
        print(f"error: {out} already exists; add --force to replace it", file=sys.stderr)
        return 1
    print(f"Wrote {out}: {r.nodes} {r.unit}s, {r.links} links, from {r.passages:,} passages.")
    if r.note:
        print(r.note)
    print("A link means similar passages, not a proven fact; ask and search do not use it. The page contains excerpts "
          "from your documents: share it with care.")
    if a.open:
        webbrowser.open(out.resolve().as_uri())
    return 0


def cmd_setup(a) -> int:
    from redstring.setup_client import SetupError, setup
    try:
        return setup(a.client, a.folder, name=a.name, allow_index=a.allow_index, env_pairs=a.env, force=a.force,
                     uvx=a.uvx, config=a.config)
    except SetupError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1


def citation_line(c) -> str:
    """One source line: PDFs by page ("r.pdf p. 1–2"), other files by line ("a.md:3-7"); --json keeps both."""
    meta = " | ".join(x for x in (c.title, c.source, (c.date or "")[:10]) if x)
    where = (f" p. {c.page_start}" + (f"–{c.page_end}" if c.page_end != c.page_start else "") if c.page_start
             else f":{c.line_start}-{c.line_end}")
    return f"[{c.n}] {c.path}{where}" + (f"  {meta}" if meta else "")


def cmd_ask(a) -> int:
    rs = Redstring(db=a.db) if a.db else Redstring()
    provider, model = llm.resolve(a.provider, a.model)
    print(f"Using {provider} ({model})", file=sys.stderr)
    overrides = {}
    for kv in a.set or []:
        k, sep, v = kv.partition("=")
        if not sep:
            raise ValueError(f"--set wants KEY=VALUE, got {kv!r}")
        overrides[k.strip()] = profiles.parse_value(v.strip())
    ans = rs.ask(a.question, style=a.style, provider=provider, model=model, budget=a.budget, profile=a.profile,
                 verify_llm=a.verify, **overrides)
    if ans.note:
        print(f"note: {ans.note}", file=sys.stderr)
    if a.json:
        print(json.dumps(ans.to_dict(), indent=1))
        return 0
    if a.show_context:
        print("Context sent:\n" + "\n\n".join(ans.context) + "\n" + "-" * 40)
    if ans.sub_queries and a.verbose:
        for s in ans.sub_queries:
            print(f"  sub-query: {s.get('query')!r} sources={s.get('sources')} dates={s.get('dates')}", file=sys.stderr)
    if a.show_evidence and ans.evidence:
        print(ans.evidence + "\n" + "-" * 40)
    print(ans.text)
    if ans.unsupported_count and ans.settings.get("mark_unsupported"):  # otherwise reported in --json only
        print(f"\n({ans.unsupported_count} sentence{'s' if ans.unsupported_count > 1 else ''} marked "
              f"[unsupported]: the cited passages do not show {'them' if ans.unsupported_count > 1 else 'it'})")
    if ans.citations:
        print("\nSources:" if ans.style == "answer" else "\nContext:")
        for c in ans.citations:
            print(citation_line(c))
    if ans.invalid_citations:
        print(f"(the answer cites {ans.invalid_citations}, which are not in the context)")
    cost = f", ${ans.cost_usd:.4f}" if ans.cost_usd is not None else ""
    calls = "3 calls" if a.verify else "2 calls"
    verify_cost = ""
    if a.verify and (ans.usage or {}).get("verify"):
        from redstring.ask import cost as usage_cost
        vc = usage_cost([ans.usage["verify"]], ans.model)
        verify_cost = f", verify ${vc:.4f}" if vc is not None else ""
    print(f"({ans.provider} {ans.model}, profile {ans.profile}, {'cached' if ans.cached else calls}{cost}{verify_cost})",
          file=sys.stderr)
    return 0


def cmd_extract(a) -> int:
    rs = Redstring(db=a.db) if a.db else Redstring()
    provider, model = llm.resolve(a.provider, a.model)
    est = rs.extract(estimate_only=True, schema=a.schema, provider=provider, model=model)
    for path, why in est.skipped:
        print(f"  skipped {path}: {why}", file=sys.stderr)
    if not est.packs:
        print("Nothing to extract: every indexed document is already extracted.")
        return 0
    cost = ("cost unknown for this model" if est.cost_usd is None
            else f"about ${est.cost_usd:.2f}" if est.cost_usd >= 0.01 else f"about ${est.cost_usd:.4f}")
    print(f"Claim extraction with {provider} ({model}), schema {a.schema}:\n"
          f"  {est.documents:,} documents, {est.chunks:,} chunks, {est.packs:,} calls, {est.prompt_tokens:,} prompt tokens, "
          f"~{est.completion_tokens:,} completion tokens (estimated): {cost}\n  ({extract_folder.PHASE2_REFERENCE})")
    if a.estimate:
        return 0
    if not a.yes:
        if not sys.stdin.isatty():
            print("Not a terminal: rerun with --yes to proceed.", file=sys.stderr)
            return 1
        if input("Proceed? [y/N] ").strip().lower() not in ("y", "yes"):
            print("Cancelled.")
            return 0
    r = rs.extract(schema=a.schema, provider=provider, model=model, workers=a.workers,
                   progress=lambda d, n: print(f"\r  {d:,}/{n:,} calls", end="" if d < n else "\n", file=sys.stderr,
                                               flush=True))
    cost = f", ${r.cost_usd:.4f}" if r.cost_usd is not None else ""
    print(f"{r.claims:,} claims kept, {r.rejected:,} rejected, {r.failed_packs} failed calls; "
          f"{r.prompt_tokens:,} + {r.completion_tokens:,} new tokens{cost}")
    if r.failed_packs:
        print("Documents with a failed call stay pending: rerun redstring extract (finished calls are cached).")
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
              f"words      {s['words']:,}\nchunker    {s['chunker']}" + (f"\nignored    {s['ignored']} files (.redstringignore)"
                                                                       if s["ignored"] else ""))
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
    elif a.what == "entities":
        es = rs.entities(a.top)
        if a.json:
            print(json.dumps(es, indent=1))
            return 0
        for e in es:
            print(f"{e['claims']:>5}  {e['name']} ({e['type']})")
        if not es:
            print("No entities yet: run redstring extract (optional, costs tokens).")
    elif a.what == "claims":
        cs = rs.claims(a.file.replace("\\", "/") if a.file else None)
        if a.json:
            print(json.dumps(cs, indent=1))
            return 0
        for c in cs:
            status = "" if c["status"] == "asserted" else f" [{c['status']}]"
            print(f"{c['path']}  {c['subject']} --{c['relation']}--> {c['object_text'] or c['object']}{status}"
                  f"\n    \"{c['evidence'][:160]}\"")
        if not cs:
            print("No claims yet: run redstring extract (optional, costs tokens).")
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
    s.add_argument("--embed-batch-size", type=_positive, default=vector.EMBED_BATCH_SIZE, metavar="N",
                   help=f"texts per embedding call (default {vector.EMBED_BATCH_SIZE}); larger needs much more RAM")
    s.add_argument("--chunker", choices=segment.CHUNKERS,
                   help="new index only (default words-v1); an existing index keeps its chunker")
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
    s.add_argument("--profile", choices=list(profiles.PROFILES), default=profiles.DEFAULT,
                   help=f"answer settings (default {profiles.DEFAULT} = hybrid ranking); v0.1 = vector only, v0.2 = Phase 5 fixes")
    s.add_argument("--set", action="append", metavar="KEY=VALUE",
                   help=f"override one profile setting ({', '.join(profiles.PROFILES[profiles.DEFAULT])})")
    s.add_argument("--verify", action="store_true",
                   help="one extra LLM call to check citations the local check cannot judge (costs tokens)")
    s.add_argument("--show-evidence", action="store_true", help="print the evidence list (evidence_first)")
    s.add_argument("-v", "--verbose", action="store_true", help="print the sub-queries")
    s.add_argument("--db", help=db_help)
    s.set_defaults(fn=cmd_ask)

    s = sub.add_parser("search", help="find passages (local, free, no API key): the same results as the MCP search tool")
    s.add_argument("query")
    s.add_argument("--k", type=_k, default=10, help=f"passages to show, 1-{MAX_K} (default 10)")
    s.add_argument("--json", action="store_true", help="the MCP tool's JSON result")
    s.add_argument("--profile", choices=list(profiles.PROFILES), default=profiles.DEFAULT,
                   help=f"ranking settings (default {profiles.DEFAULT}); v0.5 = hybrid vector + keyword")
    s.add_argument("--db", help=db_help)
    s.set_defaults(fn=cmd_search)

    s = sub.add_parser("map", help="write one offline HTML page of how the indexed documents connect (local, free, "
                                   "no API key)")
    s.add_argument("folder", nargs="?", help="the indexed folder (default: the index found from the current folder "
                                             "upwards)")
    s.add_argument("--out", default="map.html", help="the page to write (default: map.html in the current folder)")
    s.add_argument("--open", action="store_true", help="open the page in the browser")
    s.add_argument("--force", action="store_true", help="replace the --out file if it exists")
    s.set_defaults(fn=cmd_map)

    s = sub.add_parser("extract", help="optional claim extraction (costs tokens; shows an estimate first)")
    s.add_argument("--estimate", action="store_true", help="print the estimate only")
    s.add_argument("--yes", action="store_true", help="proceed without asking")
    s.add_argument("--schema", default="news", help="news (default) or a path to a schema YAML")
    s.add_argument("--provider", choices=["wandb", "groq", "openrouter", "custom"])
    s.add_argument("--model")
    s.add_argument("--workers", type=int, default=4, help="parallel calls (default 4)")
    s.add_argument("--db", help=db_help)
    s.set_defaults(fn=cmd_extract)

    s = sub.add_parser("mcp", help="MCP server (stdio) over an index: search, ask, get_document (+ graph tools with "
                                         "claims); needs the [mcp] extra")
    s.add_argument("--db", help=db_help)
    s.add_argument("--folder", help="the folder: without --db, its index is created or updated in the background; with "
                                    "--db, only says where the indexed files are")
    s.add_argument("--allow-index", action="store_true",
                   help="add the index_new_files tool (re-index the --folder on request)")
    s.add_argument("--graph-tools", action="store_true",
                   help="always add resolve_entity, facts_about, path_between (default: only when the index has "
                        "claims at startup)")
    s.add_argument("--provider", choices=["wandb", "groq", "openrouter", "custom"], help="for the ask tool")
    s.add_argument("--model", help="for the ask tool")
    s.add_argument("--profile", choices=list(profiles.PROFILES), default=profiles.DEFAULT,
                   help=f"settings for search and ask (default {profiles.DEFAULT}); v0.5 = hybrid vector + keyword")
    s.set_defaults(fn=cmd_mcp)

    s = sub.add_parser("setup", help="add a Redstring MCP server for <folder> to Claude Desktop, Cursor or Claude Code")
    s.add_argument("client", choices=["claude-desktop", "cursor", "claude-code"])
    s.add_argument("folder", help="the folder of documents (indexed by the server on first start)")
    s.add_argument("--name", default="redstring", help="server name in the client (default redstring)")
    s.add_argument("--allow-index", action="store_true", help="also give the client the index_new_files tool")
    s.add_argument("--env", action="append", metavar="KEY=VALUE",
                   help="provider key for the ask tool, e.g. GROQ_API_KEY=...; stored in plain text in the config")
    s.add_argument("--force", action="store_true", help="replace a different server with the same name")
    s.add_argument("--uvx", action="store_true", help="run the server through uvx instead of this installation")
    s.add_argument("--config", help="the client config file to edit (when it is not found, or several are)")
    s.set_defaults(fn=cmd_setup)

    s = sub.add_parser("inspect", help="documents, chunks and stats of the index")
    s.add_argument("what", nargs="?", default="stats", choices=["stats", "docs", "chunks", "entities", "claims"])
    s.add_argument("file", nargs="?", help="for `inspect chunks` / `inspect claims`: path relative to the indexed folder")
    s.add_argument("--top", type=int, default=50, help="for `inspect entities`: how many")
    s.add_argument("--db", help=db_help)
    s.add_argument("--json", action="store_true")
    s.set_defaults(fn=cmd_inspect)

    a = p.parse_args(argv)
    try:
        rc = a.fn(a)
        if not sys.stdout.closed:  # the MCP stdio transport closes stdout when it ends
            sys.stdout.flush()  # a closed pipe shows up here, not in Python's own exit-time flush
        return rc
    except (FileNotFoundError, NotADirectoryError, ValueError, RuntimeError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    except openai.OpenAIError as e:  # message and status only; keys are never part of it
        print(f"error from the LLM provider: {type(e).__name__}: {e}", file=sys.stderr)
        return 1
    except OSError as e:
        if not _pipe_closed(e):
            raise
        try:  # the leftover buffer goes nowhere instead of raising again when Python exits
            os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        except (OSError, ValueError):
            pass
        return 1


if __name__ == "__main__":
    sys.exit(main())
