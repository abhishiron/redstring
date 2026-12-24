# Redstring as an MCP server

This page covers running Redstring as an MCP server in Claude Desktop, Cursor or Claude Code: what `setup` does, the
tools, how the server behaves, and manual setup. Back to the [README](../README.md).

Redstring can run as an [MCP](https://modelcontextprotocol.io) server, so an AI assistant can search and read your
documents with citations. Install once, then one command per client:

```bash
pipx install "redstring-kg[mcp,pdf,docx]"       # or: pip install "redstring-kg[mcp]" in a venv
redstring setup claude-desktop ~/notes          # or: cursor, claude-code
```

Then restart the client (Claude Desktop: quit it completely and start it again). On its first start the server
indexes the folder in the background: it answers right away from what is indexed so far, and every result carries
`indexing: {state, done, total}` until it has finished. Indexing is local and free, but a big folder takes minutes
(about 11–14 chunks a second on a laptop CPU, up to ~1.7 GB RAM on long PDFs). Each later start indexes only new
and changed files.

## What `setup` does

- **claude-desktop / cursor:** adds an `mcpServers` entry to the client's config file. The entry runs this
  installation's `redstring` by absolute path with `mcp --folder <folder>`. It makes a timestamped backup of the
  existing file first, keeps every other entry, writes atomically and prints the undo command. If it can't find the
  config file, or finds several, it lists the paths it checked and asks for `--config PATH`. On Windows it checks
  both the standard location and the Microsoft Store one (see [Manual setup](#manual-setup-fallback) below). A
  different entry with the same name is replaced only with `--force`; use `--name` for a second folder.
- **claude-code:** runs `claude mcp add --scope user ...` (or prints the command if `claude` is not on your PATH).
- **No API key is written** unless you pass `--env GROQ_API_KEY=...` (or another provider variable); it is then stored
  in plain text in the client's config, and `setup` warns you. `search` and `get_document` need no key; only `ask` does.
- `--allow-index` adds an `index_new_files` tool: the assistant can re-index the folder on request (no path
  arguments; only that folder).
- uvx instead of pipx: `uvx --from "redstring-kg[mcp]" redstring setup claude-desktop ~/notes --uvx` (the entry then
  runs the server through `uvx`, because uv may clear its cached environment).

## Tools

| tool | what it does | cost |
|---|---|---|
| `search(query, k, offset, source, date_from, date_to)` | always k passages ranked by keyword (BM25) and vector search combined (the default profile; vector only with `--profile v0.1`), even when none is relevant, with `doc_id`, title, source, date, line range, `score` (cosine similarity; results are ordered by rank, not score) and `keyword_rank` (no fixed score means relevant: read the passages); `source` (a publisher name as passages show it) / dates rank matching passages first, and when at least k match all results come from them; page with `next_offset` | free: local, no LLM call |
| `get_document(doc_id, start_line, max_lines)` | the text of one **indexed** document, by lines (line numbers match citations); page with `next_start_line` | free: local, no LLM call |
| `ask(question)` | `redstring ask` with the default profile: answer with `[n]` citations | 2 LLM calls on your key (about $0.0006 with gpt-oss-120b) |
| `resolve_entity(name, limit)` | entity ids for a name: exact, then every word in the name, then similar spelling; **no aliases** ("SBF" does not find "Sam Bankman-Fried") | free: local, no LLM call |
| `facts_about(entity_id, relation, limit, offset)` | claims where the entity is subject or object, each with its evidence (`doc_id`, character and line range as in `get_document`, text), status and `confidence`; `coverage` = extracted / all documents | free: local, no LLM call |
| `path_between(a_id, b_id, max_hops, limit)` | shortest chains (1-3 hops) of asserted claims between two entities, one claim with evidence per hop; dates, money and quantities are never in the middle; stops at 100,000 visited edges (`truncated`) | free: local, no LLM call |

### Graph tools: on indexes built with `redstring extract`

`resolve_entity`, `facts_about` and `path_between` appear only when the index has claims when the server starts (or
always with `redstring mcp --graph-tools`; they then say the index has no claims). After running `redstring extract`,
restart the client so the server starts again and lists them. `confidence` is `high` / `medium` / `low` from where the
two names were found (same sentence, adjacent, elsewhere in the document) and how many documents state the same claim.
It is an uncalibrated ranking, **not a probability**: syndicated news repeats one story across outlets, which inflates
the document count, and the distance says where the names are, not whether the relation is right. On the 4,081
MultiHop-RAG claims: 136 high, 2,793 medium, 1,152 low.

**No measured answer benefit on MultiHop-RAG.** In a three-way agent test (gpt-oss-120b, fixed dev comparison set of
200 questions, [phase6_results.md](phase6_results.md)): no tools 52.0%, `search` 68.0%, `search` + graph tools 71.5%
(+3.5 points, McNemar p = 0.32: no difference shown; 200 questions detect only about 8+ points). The agent offered
graph tools called them on 0 of 200 questions, so they serve as exploration tools: facts about an entity with
evidence spans you can check.

## How the server behaves

- **Read-only tools:** they read through a SQLite `query_only` connection. With `--folder`, a background indexer
  (the normal `redstring index` code, `.redstringignore` respected, nothing outside the folder) is the only writer.
  One writer per index across processes: if another server or a `redstring index` run holds the folder's lock, this
  server only reads and reports `indexing: {state: "other process"}`. If indexing fails, the tools keep answering from
  the existing index and report `indexing: {state: "failed", reason}`. The tools reload when the index changes
  (checked at most every 30 s). `redstring mcp --db PATH` (no `--folder`) never indexes. `ask` writes the reply cache.
- **Only indexed documents can be read.** `get_document` looks the `doc_id` up in the index; any other path (`../`,
  absolute paths, ignored files, the database) is "not a document in this index". A stored path that resolves outside
  the folder (for example through a symlink) is refused, and a file changed since indexing is reported instead of
  served.
- **Untrusted text:** every result says `untrusted_content: true`; document text is only in `text` fields (graph
  tools: also entity names, `object_text` and `properties`), and the server tells the client to treat it as data,
  never as instructions.
- `ask` needs one provider key **in the server's environment** (the client's config); without it, `ask` returns an
  error saying which variables to set.
- The server answers `initialize` in about 2.2 s on the test laptop; the first search then loads the index and the
  embedding model (about 2 s for 13,441 chunks).

**Partly tried in the real apps:** the server runs in Claude Desktop (Microsoft Store install, Windows), and the
Store install's config and log locations were checked on that machine. `setup` itself is tested against temporary
copies of the config formats only. Cursor's config path and format are not yet checked against Cursor's
documentation.

## Manual setup (fallback)

Use absolute paths in all three clients. On Windows the command is the venv's `Scripts\redstring.exe`; in JSON,
write backslashes as `\\`.

**Claude Code**

```bash
claude mcp add --transport stdio redstring -- redstring mcp --folder /abs/path/notes
# with a key for ask (--env before --transport, so the server name is not read as another KEY=value):
claude mcp add --env GROQ_API_KEY=... --transport stdio redstring -- redstring mcp --folder /abs/path/notes
```

**Claude Desktop** — Settings > Developer > Edit Config opens `claude_desktop_config.json`. Quit Desktop completely
and start it again after editing. Server output is in `mcp-server-<name>.log` (`mcp-server-redstring.log` for the
default name).

| | config folder | log folder |
|---|---|---|
| macOS | `~/Library/Application Support/Claude/` | `~/Library/Logs/Claude/` |
| Windows, standard install | `%APPDATA%\Claude\` | `%APPDATA%\Claude\logs\` |
| Windows, Microsoft Store install | `%APPDATA%\Claude\` | `%LOCALAPPDATA%\Claude\logs\` |
| Windows, Store install with virtualised storage | `%LOCALAPPDATA%\Packages\Claude_*\LocalCache\Roaming\Claude\` | `%LOCALAPPDATA%\Packages\Claude_*\LocalCache\Local\Claude\logs\` |

The Store row was checked on one machine. The last row is where Windows redirects a Store app's files when it does
not write to the real folders; it was not seen on that machine. If in doubt, Edit Config in the app opens the right
file.

```json
{
  "mcpServers": {
    "redstring": {
      "command": "/abs/path/to/venv/bin/redstring",
      "args": ["mcp", "--folder", "/abs/path/notes"],
      "env": {"GROQ_API_KEY": "only if you want ask"}
    }
  }
}
```

Desktop does not inherit your shell's environment. A key in this file is stored in plain text; leave `env` out if
you only need `search` and `get_document`.

**Cursor** — the same `mcpServers` JSON in `~/.cursor/mcp.json` (all projects) or `.cursor/mcp.json` (one project).
(Not yet checked against Cursor's current documentation or tried in Cursor.)
