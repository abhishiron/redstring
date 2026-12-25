"""redstring map: one offline HTML page of how the indexed documents connect, built from the stored embeddings only (no
LLM, no API key, no network). Two documents are linked by their closest passages: pairs where each passage is among
the other's K nearest passages in other documents (mutual nearest neighbours) and the similarity passes a floor. A link
means "similar passages", not a proven fact; ask and search never use it. With one or two documents the cards are their
sections (Markdown or Word headings) or pages (PDF, named by their numbered headings) instead, and consecutive cards
are never linked."""
import json
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from redstring import loaders, vector
from redstring.ingest import file_text

K = 5  # a pair of passages counts when each is among the other's 5 nearest
LINKS = 3  # each card keeps its 3 strongest links
PAIRS_SHOWN = 3  # passage pairs shown when a link is clicked
SCORE_PAIRS = 5  # a link's strength: the sum of its 5 closest pairs
MAX_NODES = 150  # more cards than this: the most connected 150 are shown, and the page says so
FLOOR = 0.45  # cosine similarity after centring on all passages, between documents
FLOOR_SECTIONS = 0.25  # within one or two documents: centred on their own passages, similarities run lower
SMALL = 200  # 3+ documents but fewer passages than this: centring would remove the meaning they share, so skip it
FLOOR_SMALL = 0.70  # plain cosine floor for those small folders; SMALL and FLOOR_SMALL chosen on a few small folders
NEIGHBOURS = 2  # passages this close in one document are never linked: they overlap and share words
# with one or two documents, cards next to each other (pages, sections) are never linked either: the distant links are
# the useful ones
BLOCK_BYTES = 32 << 20  # similarity rows at a time: memory for a block is a few times this, besides the embeddings
EXCERPT = 330  # characters of a passage shown
TEMPLATE = Path(__file__).with_name("map_page.html")

_TOKEN = re.compile(r"[A-Za-z][\w.\-/]{2,}")
STOP = set("""
about above across after again all already also although always and another any are asks because become becomes been
before being below between both but can cannot come comes contain contains could did does doing done down during
each early either enough every existing false few first for from further get gets give gives given goes had has have
having her here hers him his how into its itself just keep keeps known last later least less like made make makes
many may might more most mostly much must need needs never next nor not now off often once one only onto other
others our out over own part passed per plus put rather same see seen set sets she should shown shows since some
stays still such take takes than that the their them then there these they this those though three through together
too true two under until upon use used uses using very want was way well were what when where whether which while
who whole whose why will with within without would yet you your""".split())


@dataclass
class MapReport:
    path: Path
    unit: str  # document, section or page
    nodes: int  # cards on the page
    total: int  # cards before the 150 cap
    links: int
    passages: int
    note: str | None = None


def write(rs, out: Path, force: bool = False) -> MapReport:
    """Build the map of rs's index and write it to `out`; an existing file is replaced only with force."""
    graph = build(rs.store(), rs.folder, rs.folder.resolve().name or str(rs.folder))
    html = render(graph)
    with open(out, "w" if force else "x", encoding="utf-8", newline="\n") as f:  # "x": FileExistsError, never overwrite
        f.write(html)
    return MapReport(out, graph["unit"], len(graph["nodes"]), graph["total"], len(graph["edges"]), graph["passages"],
                     graph["note"])


def build(store, folder: Path, title: str, block_bytes: int | None = None) -> dict:
    """The page's data: cards (nodes), links (edges) with their passage pairs, and counts."""
    db = store.db
    docs = {r["id"]: dict(r) for r in db.execute(
        "SELECT id, path, title, page_labels, body_line FROM documents ORDER BY path")}
    n = db.execute("SELECT COUNT(*) FROM chunks").fetchone()[0]
    if not docs or not n:
        raise ValueError("The index has no passages to map. Run: redstring index <folder>")
    X = np.empty((n, vector.DIM), np.float32)  # filled row by row: no second copy of the embeddings
    meta = []  # (chunk id, doc id, ord, line_start, line_end, page_start, char_start, char_end)
    for i, r in enumerate(db.execute("SELECT id, doc_id, ord, line_start, line_end, page_start, char_start, char_end,"
                                     " embedding FROM chunks ORDER BY doc_id, ord")):
        X[i] = np.frombuffer(r["embedding"], np.float32)
        meta.append(tuple(r)[:8])
    single = len(docs) < 3
    small = not single and n < SMALL
    if len(docs) == 1:  # one document: the page is named after it, not its folder
        only = next(iter(docs.values()))
        title = only["title"] or Path(only["path"]).name
    if not small:
        X -= X.mean(axis=0, dtype=np.float64).astype(np.float32)  # centring removes what every passage shares
    norms = np.linalg.norm(X, axis=1, keepdims=True)
    X /= np.where(norms > 0, norms, 1)

    pos = None
    if single:
        node_of, pos_of, nodes, unit = _sections(store, folder, docs, meta)
        pos = np.array(pos_of)
    else:
        node_of = [m[1] for m in meta]
        nodes = {d: {"n": doc["title"] or doc["path"], "p": doc["path"]} for d, doc in docs.items()}
        unit = "document"
    node = np.array(node_of)
    top, sim = nearest(X, node, np.array([m[1] for m in meta]), np.array([m[2] for m in meta]), pos, block_bytes)
    del X
    kept = links(mutual_pairs(top, sim, FLOOR_SECTIONS if single else FLOOR_SMALL if small else FLOOR), node_of)

    total, note = len(nodes), None
    if total > MAX_NODES:
        degree, strength = Counter(), Counter()
        for (a, b), (score, _) in kept.items():
            degree.update((a, b))
            strength[a] += score
            strength[b] += score
        shown = set(sorted(nodes, key=lambda x: (-degree[x], -strength[x], nodes[x]["p"]))[:MAX_NODES])
        nodes = {k: v for k, v in nodes.items() if k in shown}
        kept = {k: v for k, v in kept.items() if k[0] in shown and k[1] in shown}
        note = f"Showing the {MAX_NODES} most connected of {total:,} {unit}s."

    shown = {k: distinct(pairs) for k, (_, pairs) in kept.items()}
    texts = _texts(db, {meta[x][0] for pairs in shown.values() for p in pairs for x in p[1:]})
    df = Counter()
    for r in db.execute("SELECT text FROM chunks"):  # one pass: word counts only, texts are not kept
        df.update(_tokens(r[0]))
    rare = max(12, n * 0.03)
    paths = {d: doc["path"] for d, doc in docs.items()}
    labels = {d: json.loads(doc["page_labels"]) if doc["page_labels"] else None for d, doc in docs.items()}
    last = {m[1]: m[2] for m in meta}  # each document's last passage (meta is in document order)

    def side(i, words):
        cid, d, o, ls, le, page, _, _ = meta[i]
        if page:
            where = f"page {labels[d][page - 1] if labels[d] and page <= len(labels[d]) else page}"
        else:
            where = f"line {ls}" if ls == le else f"lines {ls}-{le}"
        return {"d": node_of[i], "f": paths[d], "w": where, "x": excerpt(texts[cid], words, o > 0, o < last[d])}

    edges = []
    for (a, b), (score, pairs) in sorted(kept.items()):
        shown_pairs = []
        for s, i, j in shown[(a, b)]:
            common = _tokens(texts[meta[i][0]]) & _tokens(texts[meta[j][0]])
            words = sorted((w for w in common if df[w] <= rare and len(w) > 3), key=lambda w: (df[w], -len(w), w))[:5]
            shown_pairs.append({"s": round(s, 2), "a": side(i, words), "b": side(j, words), "w": words})
        edges.append({"a": a, "b": b, "s": round(score, 2), "n": len(pairs), "l": shown_pairs})
    count = Counter(node_of)
    return {"title": title, "unit": unit, "note": note, "total": total, "passages": n, "edges": edges,
            "nodes": [{"id": k, "n": v["n"], "p": v["p"], "c": count[k]} for k, v in nodes.items()]}


def nearest(X: np.ndarray, node: np.ndarray, doc: np.ndarray, ordn: np.ndarray, pos: np.ndarray | None = None,
            block_bytes: int | None = None) -> tuple[np.ndarray, np.ndarray]:
    """Each passage's K nearest passages on other cards, as (indices, similarities); -inf where there are fewer. Rows
    are done a block at a time, so memory stays near block_bytes however many passages there are. pos (one or two
    documents: each passage's card position in its document): also skip passages within NEIGHBOURS of each other, and
    passages on consecutive cards, in one document."""
    n = len(X)
    k = min(K, n - 1)
    top, sim = np.zeros((n, max(k, 0)), np.int64), np.full((n, max(k, 0)), -np.inf, np.float32)
    if k < 1:
        return top, sim
    rows = max(1, (block_bytes or BLOCK_BYTES) // (4 * n))
    for a in range(0, n, rows):
        b = min(n, a + rows)
        S = X[a:b] @ X.T
        S[node[a:b, None] == node[None, :]] = -np.inf
        if pos is not None:
            near = (np.abs(ordn[a:b, None] - ordn[None, :]) <= NEIGHBOURS) | (np.abs(pos[a:b, None] - pos[None, :]) <= 1)
            S[(doc[a:b, None] == doc[None, :]) & near] = -np.inf
        idx = np.argpartition(S, -k, axis=1)[:, -k:]
        top[a:b], sim[a:b] = idx, np.take_along_axis(S, idx, axis=1)
    return top, sim


def mutual_pairs(top: np.ndarray, sim: np.ndarray, floor: float) -> list[tuple[float, int, int]]:
    """(similarity, i, j) for i < j where each is among the other's nearest and the similarity passes the floor."""
    # rounded: blocks of another size round float32 sums differently, and ties must not depend on that
    near = {(i, int(j)): round(float(s), 6) for i in range(len(top)) for j, s in zip(top[i], sim[i]) if s > -np.inf}
    return [(s, i, j) for (i, j), s in near.items() if i < j and (j, i) in near and s > floor]


def links(pairs: list[tuple[float, int, int]], node_of: list) -> dict:
    """{(card a, card b): (strength, its passage pairs, closest first, each as (s, passage on a, passage on b))} for the
    links each card keeps: its LINKS strongest."""
    by = defaultdict(list)
    for s, i, j in pairs:
        a, b = node_of[i], node_of[j]
        by[(min(a, b), max(a, b))].append((s, i, j) if a < b else (s, j, i))
    score = {k: sum(sorted((s for s, _, _ in v), reverse=True)[:SCORE_PAIRS]) for k, v in by.items()}
    best = defaultdict(list)
    for k, s in score.items():
        best[k[0]].append((-s, k))
        best[k[1]].append((-s, k))
    keep = {k for v in best.values() for _, k in sorted(v)[:LINKS]}
    return {k: (score[k], sorted(by[k], key=lambda p: (-p[0], p[1], p[2]))) for k in keep}


def distinct(pairs: list[tuple[float, int, int]]) -> list[tuple[float, int, int]]:
    """The closest PAIRS_SHOWN pairs that show no passage twice."""
    out, seen = [], set()
    for p in pairs:
        if len(out) < PAIRS_SHOWN and not seen & {p[1], p[2]}:
            out.append(p)
            seen.update(p[1:])
    return out


def excerpt(text: str, words: list[str], before: bool = False, after: bool = False) -> str:
    """About EXCERPT characters of a passage, placed to show as many of the shared words as it can, with "…" only
    where text was cut: by the excerpt, or because the document goes on before or after the passage."""
    x = " ".join(re.sub(r"\*\*|`|(?<!\w)#+ |\|[-:| ]+\|", " ", text).split())
    if len(x) <= EXCERPT:
        return ("… " if before else "") + x + (" …" if after else "")
    hits = sorted(m.start() for w in words for m in re.finditer(r"(?<!\w)" + re.escape(w) + r"(?!\w)", x, re.I))
    a = max((max(0, h - 60) for h in hits), key=lambda s: sum(s <= h < s + EXCERPT - 20 for h in hits), default=0)
    a = min(a, len(x) - EXCERPT)
    if a:
        a = x.find(" ", a) + 1
    return ("… " if a or before else "") + x[a:a + EXCERPT] + (" …" if a + EXCERPT < len(x) or after else "")


def render(graph: dict) -> str:
    """The page: the template with the data in its one <script>."""
    page = TEMPLATE.read_text(encoding="utf-8")
    assert page.count("/*DATA*/") == 1
    return page.replace("/*DATA*/", script_json(graph))


def script_json(data) -> str:
    """JSON that is safe inside <script>: document text can hold "</script>", "<!--" or HTML, so "<", ">" and "&" are
    written as \\u escapes (still the same JSON strings), as are the line separators U+2028 and U+2029."""
    return (json.dumps(data, ensure_ascii=False).replace("&", "\\u0026").replace("<", "\\u003c")
            .replace(">", "\\u003e").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029"))


def _tokens(text: str) -> set[str]:
    return {w.strip(".-_/").lower() for w in _TOKEN.findall(text)} - STOP


def _texts(db, ids: set[int]) -> dict[int, str]:
    out, ids = {}, sorted(ids)
    for k in range(0, len(ids), 500):
        part = ids[k:k + 500]
        out.update(db.execute(f"SELECT id, text FROM chunks WHERE id IN ({','.join('?' * len(part))})", part))
    return out


def _sections(store, folder: Path, docs: dict, meta: list) -> tuple[list[int], list[int], dict, str]:
    """One card per PDF page, or per Markdown / Word section (the middle character of the passage falls under its
    heading); passages before the first heading go on a card named after the document. Also each passage's card
    position in its document (page number, or heading number), so consecutive cards can be left unlinked."""
    by_doc = defaultdict(list)
    for m in meta:
        by_doc[m[1]].append(m)
    heads = {d: _headings(store, folder, docs[d], by_doc[d]) for d in by_doc}
    ids, nodes, node_of, pos_of, pages_only = {}, {}, [], [], True
    for _, d, _, _, _, page, cs, ce in meta:
        doc = docs[d]
        if page:
            lab = json.loads(doc["page_labels"]) if doc["page_labels"] else None
            label = lab[page - 1] if lab and page <= len(lab) else page
            head = heads[d].get(page) if isinstance(heads[d], dict) else None
            key, name, at = (d, "page", page), f"{label}: {head}" if head else f"Page {label}", page
        else:
            pages_only = False
            above = [h for h in heads[d] if h[0] <= (cs + ce) / 2]
            at = len(above)
            key, name = ((d, "head", above[-1][0]), above[-1][1]) if above else ((d, "start", 0),
                                                                                  doc["title"] or doc["path"])
        if key not in ids:
            ids[key] = len(ids) + 1
            nodes[ids[key]] = {"n": f"{name} ({doc['path']})", "p": name}
        node_of.append(ids[key])
        pos_of.append(at)
    return node_of, pos_of, nodes, "page" if pages_only else "section"


def _headings(store, folder: Path, doc: dict, chunks: list) -> list[tuple[int, str]] | dict[int, str]:
    """(character offset, heading) for the Markdown (#, ##, ###) or Word (Title, Heading 1-3) headings of one
    document, or {page: name} for a PDF (_page_names). The index keeps no line breaks (words-v1) and no Word styles, so
    they come from the file, read like the indexer reads it; none if the file is gone or changed since it was indexed
    (its passages then go on one card, or its pages keep their numbers)."""
    path = folder / doc["path"]
    if path.suffix.lower() not in (".md", ".txt", ".docx", ".pdf") or not chunks:
        return []
    try:
        text, starts, _, _ = file_text(path, path.read_bytes())
    except (OSError, UnicodeDecodeError, loaders.MissingExtra, loaders.Unreadable):
        return []
    for cid in (chunks[0][0], chunks[-1][0]):  # changed file: its lines no longer match the index
        r = store.db.execute("SELECT text, char_start, char_end FROM chunks WHERE id = ?", (cid,)).fetchone()
        if " ".join(text[r["char_start"]:r["char_end"]].split()) != " ".join(r["text"].split()):
            return []
    if path.suffix.lower() == ".pdf":
        return _page_names([text[a:b] for a, b in zip(starts, starts[1:] + [len(text)])])
    lines = text.split("\n")
    starts = np.cumsum([0] + [len(line) + 1 for line in lines]).tolist()  # offset of each line in the text
    if path.suffix.lower() == ".docx":
        out, i = [], 0
        for h in _docx_headings(path):
            while i < len(lines) and lines[i].strip() != h:
                i += 1
            if i < len(lines):
                out.append((starts[i], h))
                i += 1
        return out
    out, fence = [], False
    for i, line in enumerate(lines):
        if line.lstrip().startswith(("```", "~~~")):
            fence = not fence  # "# comment" in a code block is not a heading
        elif not fence and i + 1 >= (doc["body_line"] or 1) and (m := re.match(r"#{1,3} +(.+)", line)):
            name = " ".join(re.sub(r"[*`]", "", m[1]).split()).rstrip("# ")
            if name:
                out.append((starts[i], name))
    return out


# a numbered heading: "2.3 Database design" (two levels or more, so "1. Install it" list items are not headings), a
# capital after the number, at most 12 words, no full stop at the end (a sentence) and no page number (a contents line)
_NUMBERED = re.compile(r"(\d+(?:\.\d+)+)\.? +([A-Z](?:\S* +){0,11}\S*)")


def _page_names(pages: list[str]) -> dict[int, str]:
    """{page: name}: the first numbered heading on the page, else the last one before it with "(continued)". A
    heading counts only if its number comes after the previous heading's, so a contents page or a cross-reference
    cannot name pages; when a number repeats (a contents page without page numbers), its last use counts. Fewer than
    2 headings: no names, the pages keep their numbers."""
    found = {}  # number -> (page, line, title): later uses replace earlier ones
    for p, page in enumerate(pages, 1):
        for i, line in enumerate(page.split("\n")):
            m = _NUMBERED.fullmatch(" ".join(line.split()))
            if m and not re.search(r"[.:;,]$| \d+$", m[2]):
                found[tuple(map(int, m[1].split(".")))] = (p, i, m[2])
    heads, last = [], ()
    for num, (p, i, title) in sorted(found.items(), key=lambda kv: kv[1][:2]):  # in reading order
        if num > last:
            heads.append((p, title))
            last = num
    if len(heads) < 2:
        return {}
    names, h = {}, 0
    for p in range(1, len(pages) + 1):
        own = [t for q, t in heads if q == p]
        while h < len(heads) and heads[h][0] <= p:
            h += 1
        if own:
            names[p] = own[0]
        elif h:
            names[p] = f"{heads[h - 1][1]} (continued)"
    return names


def _docx_headings(path: Path) -> list[str]:
    """Title and Heading 1-3 paragraphs, in order, as the loader writes them (stripped, ligatures expanded)."""
    try:
        import docx
        d = docx.Document(str(path))
    except Exception:  # no python-docx, or a file it cannot open (it raises several kinds): no section cards
        return []
    return [p.text.strip().translate(loaders.LIGATURES) for p in d.paragraphs if p.text.strip() and p.style is not None
            and (p.style.name == "Title" or re.fullmatch(r"Heading [1-3]", p.style.name))]
