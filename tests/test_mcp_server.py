"""The MCP server over the tools: schemas, structured results, errors, stdio hygiene. Skipped without the [mcp] extra."""
import asyncio
import json
import os
import subprocess
import sys

import pytest

pytest.importorskip("mcp")

from mcp.shared.memory import create_connected_server_and_client_session  # noqa: E402

from redstring.api import Redstring  # noqa: E402
from redstring.mcp_server import build_server  # noqa: E402
from redstring.tools import Tools  # noqa: E402
from test_graph_tools import graph  # noqa: E402,F401  (fixture)
from test_tools import fakes, folder  # noqa: E402,F401  (fixtures)

GRAPH = {"resolve_entity", "facts_about", "path_between"}


def run(folder, fn, **kw):
    async def go():
        server = build_server(Tools(Redstring(folder, read_only=True)), **kw)
        async with create_connected_server_and_client_session(server._mcp_server) as s:
            return await fn(s)
    return asyncio.run(go())


def test_tools_listed_with_strict_schemas(folder):
    tools = {t.name: t for t in run(folder, lambda s: s.list_tools()).__dict__["tools"]}
    assert set(tools) == {"search", "ask", "get_document"}
    for t in tools.values():
        assert t.inputSchema["additionalProperties"] is False
        assert t.outputSchema and "untrusted_content" in t.outputSchema["properties"]
        assert t.annotations.readOnlyHint
    k = tools["search"].inputSchema["properties"]["k"]
    assert (k["minimum"], k["maximum"]) == (1, 50)
    assert tools["search"].inputSchema["properties"]["query"]["maxLength"] == 1000
    assert tools["get_document"].inputSchema["properties"]["doc_id"]["maxLength"] == 1024
    assert "Free" in tools["search"].description and "Free" in tools["get_document"].description
    assert "even when none is relevant" in tools["search"].description
    assert "2 LLM calls" in tools["ask"].description and "$0.0006" in tools["ask"].description


def test_calls_return_structured_results_and_actionable_errors(folder):
    async def calls(s):
        return [await s.call_tool("search", {"query": "budget", "k": 2}),
                await s.call_tool("get_document", {"doc_id": "note0.md", "max_lines": 3}),
                await s.call_tool("get_document", {"doc_id": "../outside.txt"}),
                await s.call_tool("search", {"query": "budget", "k": 99}),
                await s.call_tool("search", {"query": "budget", "extra": 1}),
                await s.call_tool("ask", {"question": "Was the budget approved?"})]
    search, doc, outside, bounds, extra, ask = run(folder, calls)
    assert not search.isError and len(search.structuredContent["passages"]) == 2
    assert search.structuredContent["untrusted_content"] is True
    assert not doc.isError and doc.structuredContent["end_line"] == 3
    assert outside.isError and "is not a document in this index" in outside.content[0].text
    assert bounds.isError and "less than or equal to 50" in bounds.content[0].text
    assert extra.isError and "extra" in extra.content[0].text.lower()
    assert ask.isError and "No LLM provider key" in ask.content[0].text  # no key in this test's environment


def test_stdio_stdout_carries_only_json_rpc(folder):
    msgs = [{"jsonrpc": "2.0", "id": 1, "method": "initialize",
             "params": {"protocolVersion": "2025-06-18", "capabilities": {},
                        "clientInfo": {"name": "test", "version": "0"}}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
            {"jsonrpc": "2.0", "id": 3, "method": "tools/call",
             "params": {"name": "get_document", "arguments": {"doc_id": "sub/deep.txt"}}}]
    p = subprocess.Popen([sys.executable, "-m", "redstring.cli", "mcp", "--db",
                          str(folder / ".redstring" / "redstring.db")], stdin=subprocess.PIPE,
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8")
    out = []
    try:
        for m in msgs:
            p.stdin.write(json.dumps(m) + "\n")
            p.stdin.flush()
            if "id" in m:
                out.append(p.stdout.readline())
    finally:
        p.stdin.close()
        p.wait(timeout=30)
    rest = p.stdout.read()
    replies = [json.loads(line) for line in out + rest.splitlines() if line.strip()]
    assert [r["id"] for r in replies] == [1, 2, 3]
    import redstring
    info = replies[0]["result"]["serverInfo"]  # Redstring's own version, not the mcp library's (backlog 20)
    assert (info["name"], info["version"]) == ("redstring", redstring.__version__)
    assert replies[2]["result"]["structuredContent"]["text"].startswith("deep file")
    err = p.stderr.read()
    assert "redstring mcp:" in err
    assert p.returncode == 0 and "error:" not in err  # stdin closed: a clean exit (stdout is closed by then)


def test_cli_without_the_extra_says_how_to_install(monkeypatch, capsys):
    import redstring
    from redstring import cli
    for m in [m for m in sys.modules if m == "mcp" or m.startswith("mcp.") or m == "redstring.mcp_server"]:
        monkeypatch.delitem(sys.modules, m)
    monkeypatch.setitem(sys.modules, "mcp", None)  # import fails like a missing extra
    monkeypatch.delattr(redstring, "mcp_server", raising=False)
    assert cli.main(["mcp"]) == 2
    assert 'pip install "redstring-kg[mcp]"' in capsys.readouterr().err


def test_index_new_files_only_with_allow_index_and_takes_no_arguments(folder):
    from redstring.indexer import open_tools

    async def go():
        server = build_server(open_tools(folder=str(folder), allow_index=True), allow_index=True)
        async with create_connected_server_and_client_session(server._mcp_server) as s:
            listed = {t.name: t for t in (await s.list_tools()).tools}
            bad = await s.call_tool("index_new_files", {"path": "../elsewhere"})
            ok = await s.call_tool("index_new_files", {})
            return listed, bad, ok
    listed, bad, ok = asyncio.run(go())
    t = listed["index_new_files"]
    assert t.inputSchema.get("properties", {}) == {} and t.inputSchema["additionalProperties"] is False
    assert t.annotations.readOnlyHint is False and t.annotations.destructiveHint is False
    assert bad.isError
    assert not ok.isError and ok.structuredContent["state"] == "done"


def test_startup_under_three_seconds(tmp_path, capsys):
    """Process start to the initialize reply, empty folder with one file: median of 3 runs <= 3.0 s locally; CI
    runners vary in speed, so there (CI set, as GitHub Actions does) only <= 10 s catches a real regression."""
    import statistics
    import time
    (tmp_path / "a.md").write_text("hello\n", encoding="utf-8")
    init = {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
        "protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "0"}}}
    times = []
    for _ in range(3):
        t0 = time.perf_counter()
        p = subprocess.Popen([sys.executable, "-m", "redstring.cli", "mcp", "--folder", str(tmp_path)],
                             stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        p.stdin.write(json.dumps(init) + "\n")
        p.stdin.flush()
        assert json.loads(p.stdout.readline())["id"] == 1
        times.append(time.perf_counter() - t0)
        p.kill()
        p.wait()
    limit = 10.0 if os.environ.get("CI") else 3.0
    with capsys.disabled():  # the measured time is shown on every run, pass or fail
        print(f"\nstartup to initialize reply: median {statistics.median(times):.2f} s "
              f"(runs {', '.join(f'{x:.2f}' for x in times)}; limit {limit:.0f} s)")
    assert statistics.median(times) <= limit, times


def test_graph_tools_registered_only_with_claims_or_the_flag(folder, graph):
    names = lambda f, **kw: {t.name for t in run(f, lambda s: s.list_tools(), **kw).tools}  # noqa: E731
    assert not names(folder) & GRAPH
    assert GRAPH <= names(graph)
    assert not names(graph, graph_tools=False) & GRAPH
    assert GRAPH <= names(folder, graph_tools=True)
    err = run(folder, lambda s: s.call_tool("resolve_entity", {"name": "budget"}), graph_tools=True)
    assert err.isError and "This index has no claims" in err.content[0].text


def test_graph_tool_schemas_are_strict_and_describe_the_limits(graph):
    tools = {t.name: t for t in run(graph, lambda s: s.list_tools()).tools}
    for name in GRAPH:
        tl = tools[name]
        assert tl.inputSchema["additionalProperties"] is False and tl.annotations.readOnlyHint
        assert tl.outputSchema and {"untrusted_content", "coverage"} <= set(tl.outputSchema["properties"])
        assert "Free" in tl.description
    props = lambda n: tools[n].inputSchema["properties"]  # noqa: E731
    assert (props("path_between")["max_hops"]["minimum"], props("path_between")["max_hops"]["maximum"]) == (1, 3)
    assert props("path_between")["limit"]["maximum"] == 20 and props("facts_about")["limit"]["maximum"] == 50
    assert props("resolve_entity")["name"]["maxLength"] == 200
    assert "No alias matching" in tools["resolve_entity"].description
    for name in ("facts_about", "path_between"):
        d = tools[name].description
        assert "not a probability" in d and "Syndicated" in d and "uncalibrated" in d


def test_graph_tools_through_the_client(graph):
    async def calls(s):
        found = (await s.call_tool("resolve_entity", {"name": "Beta"})).structuredContent["entities"]
        beta = found[0]["entity_id"]
        acme = (await s.call_tool("resolve_entity", {"name": "Acme"})).structuredContent["entities"][0]["entity_id"]
        facts = await s.call_tool("facts_about", {"entity_id": beta, "limit": 2})
        ev = facts.structuredContent["facts"][0]["evidence"]
        doc = await s.call_tool("get_document", {"doc_id": ev["doc_id"], "start_line": ev["line_start"],
                                                 "max_lines": ev["line_end"] - ev["line_start"] + 1})
        path = await s.call_tool("path_between", {"a_id": acme, "b_id": beta, "max_hops": 1})
        extra = await s.call_tool("facts_about", {"entity_id": beta, "extra": 1})
        unknown = await s.call_tool("facts_about", {"entity_id": 999})
        return facts, ev, doc, path, extra, unknown
    facts, ev, doc, path, extra, unknown = run(graph, calls)
    fc = facts.structuredContent
    assert not facts.isError and fc["untrusted_content"] is True and fc["next_offset"] == 2
    assert fc["facts"][0]["confidence"]["level"] == "high" and "not a probability" in fc["confidence_note"]
    assert ev["text"] in doc.structuredContent["text"]
    assert path.structuredContent["found"] and path.structuredContent["paths"][0][0]["relation"] == "acquired"
    assert extra.isError and "extra" in extra.content[0].text.lower()
    assert unknown.isError and "resolve_entity" in unknown.content[0].text
