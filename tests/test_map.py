"""redstring map: one offline page of how the indexed documents connect, from the stored embeddings only. Embeddings
here are bags of words (passages that share words are close), so which documents link is known in advance."""
import json
import re
import socket
import zlib
from html.parser import HTMLParser

import numpy as np
import pytest

from redstring import cli, docmap, llm, vector
from redstring.api import Redstring

TOPICS = {
    "cert": ["Certificate authorities sign certificates for every domain they validate.",
             "Browsers verify the certificate chain, the expiry date and the revocation status.",
             "Transparency logs record each issued certificate so domain owners can audit them.",
             "Automated renewal replaces certificates weeks before they expire.",
             "Revocation lists and stapled responses tell browsers which certificates are withdrawn."],
    "bread": ["Sourdough bread rises slowly because wild yeast ferments the dough.",
              "Bakers knead the dough until gluten strands make it elastic.",
              "A hot oven with steam gives the loaf a crisp crust.",
              "Flour, water, salt and starter are the only ingredients of plain sourdough.",
              "Proofing baskets hold the shaped dough while it rises overnight."],
    "garden": ["Tomato plants need full sun, deep watering and support stakes.",
               "Compost feeds the soil with organic matter and earthworms.",
               "Mulch keeps moisture in the beds during hot summer weeks.",
               "Pruning side shoots helps tomatoes ripen before autumn frost.",
               "Rotating crops each season keeps soil diseases away from the beds."],
}


def text(topic: str, shift: int = 0, rounds: int = 3) -> str:
    s = TOPICS[topic]
    return " ".join(s[(i + shift) % len(s)] for i in range(rounds * len(s)))


@pytest.fixture(autouse=True)
def word_embeddings(monkeypatch):
    def embed(texts, batch_size=32):
        out = np.zeros((len(texts), vector.DIM), np.float32)
        for r, t in enumerate(texts):
            for w in re.findall(r"[a-z]{4,}", t.lower()):
                out[r, zlib.crc32(w.encode()) % vector.DIM] += 1
        n = np.linalg.norm(out, axis=1, keepdims=True)
        return out / np.where(n > 0, n, 1)
    monkeypatch.setattr(vector, "embed_passages", embed)


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    """No API key, no LLM and no network while a map is made."""
    for k in ("GROQ_API_KEY", "WANDB_API_KEY", "OPENROUTER_API_KEY", "REDSTRING_API_KEY", "REDSTRING_PROVIDER"):
        monkeypatch.delenv(k, raising=False)

    def refuse(*a, **kw):
        raise AssertionError("redstring map must not call an LLM or open a connection")
    monkeypatch.setattr(llm, "complete", refuse)
    monkeypatch.setattr(socket.socket, "connect", refuse)


def data(page: str) -> dict:
    return json.loads(re.search(r"const G=(.*?);\nconst \$", page, re.S)[1])


def names(g: dict) -> dict:
    return {n["id"]: n["p"] for n in g["nodes"]}


def linked(g: dict) -> set:
    nm = names(g)
    return {frozenset((nm[e["a"]], nm[e["b"]])) for e in g["edges"]}


@pytest.fixture
def folder(tmp_path):
    f = tmp_path / "notes"
    f.mkdir()
    for name, topic, shift in (("cert_a", "cert", 0), ("cert_b", "cert", 2), ("bread_a", "bread", 0),
                               ("bread_b", "bread", 3), ("garden", "garden", 0)):
        (f / f"{name}.md").write_text(f"# {name}\n\n{text(topic, shift)}\n", encoding="utf-8")
    Redstring(f).index()
    return f


# -- the command ---------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("small", [docmap.SMALL, 0], ids=["small folder, plain cosine", "large folder, centred"])
def test_folder_map_links_documents_with_similar_passages(folder, tmp_path, monkeypatch, capsys, small):
    monkeypatch.setattr(docmap, "SMALL", small)
    out = tmp_path / "map.html"
    opened = []
    monkeypatch.setattr(cli.webbrowser, "open", opened.append)
    assert cli.main(["map", str(folder), "--out", str(out), "--open"]) == 0
    assert opened == [out.resolve().as_uri()]
    printed = capsys.readouterr().out
    assert "5 documents" in printed and "not a proven fact" in printed and "share it with care" in printed
    g = data(out.read_text(encoding="utf-8"))
    assert g["unit"] == "document" and g["title"] == "notes" and g["note"] is None
    assert sorted(names(g).values()) == ["bread_a.md", "bread_b.md", "cert_a.md", "cert_b.md", "garden.md"]
    assert linked(g) == {frozenset(("cert_a.md", "cert_b.md")), frozenset(("bread_a.md", "bread_b.md"))}
    for e in g["edges"]:
        assert 1 <= len(e["l"]) <= docmap.PAIRS_SHOWN and e["n"] >= len(e["l"])
        for pair in e["l"]:
            for side, end in ((pair["a"], e["a"]), (pair["b"], e["b"])):
                assert side["d"] == end and side["f"] == names(g)[end]  # each passage with its own file
                assert re.fullmatch(r"lines? \d+(-\d+)?", side["w"]) and side["x"]


def test_no_links_says_so(tmp_path):
    f = tmp_path / "mixed"
    f.mkdir()
    for topic in TOPICS:
        (f / f"{topic}.md").write_text(f"# {topic}\n\n{text(topic, rounds=1)}\n", encoding="utf-8")
    Redstring(f).index()
    r = Redstring(f, read_only=True).map(tmp_path / "m.html")
    page = r.path.read_text(encoding="utf-8")
    assert r.links == 0 and data(page)["edges"] == []
    assert "No strong links found. These documents may be about different things." in page
    assert "if(!E.length)$('thl').style.display='none'" in page  # the slider is hidden, as is "Strongest links"


def test_never_overwrites_without_force(folder, tmp_path, capsys):
    out = tmp_path / "map.html"
    out.write_text("keep me", encoding="utf-8")
    assert cli.main(["map", str(folder), "--out", str(out)]) == 1
    assert "already exists" in capsys.readouterr().err and out.read_text(encoding="utf-8") == "keep me"
    assert cli.main(["map", str(folder), "--out", str(out), "--force"]) == 0
    assert "const G=" in out.read_text(encoding="utf-8")


def test_no_index_is_an_error(tmp_path, capsys):
    assert cli.main(["map", str(tmp_path), "--out", str(tmp_path / "m.html")]) == 1
    assert "No index" in capsys.readouterr().err and not (tmp_path / "m.html").exists()


def test_page_says_what_a_line_means(folder, tmp_path):
    page = (Redstring(folder, read_only=True).map(tmp_path / "m.html").path).read_text(encoding="utf-8")
    assert "A line means two passages are similar, not that a fact links them" in page
    assert "ask and search do not use these links" in page and "share it with care" in page


def test_above_the_cap_the_most_connected_are_shown(folder, tmp_path, monkeypatch):
    monkeypatch.setattr(docmap, "MAX_NODES", 3)
    r = Redstring(folder, read_only=True).map(tmp_path / "m.html")
    g = data(r.path.read_text(encoding="utf-8"))
    assert (r.nodes, r.total) == (3, 5) and g["note"] == "Showing the 3 most connected of 5 documents."
    assert "garden.md" not in names(g).values()  # no links: least connected
    assert all(e["a"] in names(g) and e["b"] in names(g) for e in g["edges"])


# -- one or two documents: sections and pages ----------------------------------------------------------------------
def _text_pdf():
    import importlib.util
    from pathlib import Path
    spec = importlib.util.spec_from_file_location(
        "make_fixtures", Path(__file__).parent / "fixtures" / "loaders" / "make_fixtures.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m.text_pdf


def lines_of(t: str, width: int = 70) -> list[str]:
    out, line = [], ""
    for w in t.split():
        if len(line) + len(w) + 1 > width:
            out.append(line)
            line = w
        else:
            line = f"{line} {w}".strip()
    return out + [line]


def test_pdf_pages_are_named_by_their_numbered_headings(tmp_path):
    f = tmp_path / "book"
    f.mkdir()
    pages = [["Contents", "1.1 Certificates 2", "1.2 Bread 3", "1.3 Garden 5"],  # contents lines: not headings
             ["1.1 Certificates"] + lines_of(text("cert")),
             ["1.2 Bread"] + lines_of(text("bread")) + ["1. Knead the dough until it is smooth."],  # a list item
             lines_of(text("cert", 2)),
             ["1.3 Garden"] + lines_of(text("garden")),
             lines_of(text("garden", 2)),  # like page 5, but next to it
             lines_of(text("bread", 3))]
    (f / "book.pdf").write_bytes(_text_pdf()(pages))
    Redstring(f).index()
    g = data(Redstring(f, read_only=True).map(tmp_path / "m.html").path.read_text(encoding="utf-8"))
    assert g["title"] == "book"  # one document: its title (here from the file name), not the folder name
    assert list(names(g).values()) == ["Page 1", "2: Certificates", "3: Bread", "4: Bread (continued)", "5: Garden",
                                       "6: Garden (continued)", "7: Garden (continued)"]
    assert frozenset(("2: Certificates", "4: Bread (continued)")) in linked(g)
    assert frozenset(("3: Bread", "7: Garden (continued)")) in linked(g)
    assert frozenset(("5: Garden", "6: Garden (continued)")) not in linked(g)  # consecutive pages


def test_one_pdf_gets_a_card_per_page_and_neighbours_are_not_linked(tmp_path):
    f = tmp_path / "book"
    f.mkdir()
    pages = [text("cert"), text("bread"), text("garden"), text("cert", 2), text("bread", 3)]
    (f / "book.pdf").write_bytes(_text_pdf()([lines_of(p) for p in pages]))
    Redstring(f).index()
    g = data(Redstring(f, read_only=True).map(tmp_path / "m.html").path.read_text(encoding="utf-8"))
    assert g["unit"] == "page" and sorted(names(g).values()) == [f"Page {i}" for i in range(1, 6)]
    assert frozenset(("Page 1", "Page 4")) in linked(g) and frozenset(("Page 2", "Page 5")) in linked(g)
    assert frozenset(("Page 1", "Page 2")) not in linked(g)
    side = g["edges"][0]["l"][0]["a"]
    assert side["f"] == "book.pdf" and re.fullmatch(r"page \d", side["w"])


def test_one_word_file_gets_a_card_per_heading(tmp_path):
    import docx
    f = tmp_path / "doc"
    f.mkdir()
    d = docx.Document()
    for head, level, topic, shift in (("Certificates", 1, "cert", 0), ("Bread", 1, "bread", 0),
                                      ("Garden", 1, "garden", 0), ("Certificate renewal", 2, "cert", 2),
                                      ("Sourdough again", 2, "bread", 3)):
        d.add_heading(head, level=level)
        d.add_paragraph(text(topic, shift))
    d.save(f / "notes.docx")
    Redstring(f).index()
    g = data(Redstring(f, read_only=True).map(tmp_path / "m.html").path.read_text(encoding="utf-8"))
    assert g["unit"] == "section"
    assert sorted(names(g).values()) == ["Bread", "Certificate renewal", "Certificates", "Garden", "Sourdough again"]
    assert frozenset(("Certificates", "Certificate renewal")) in linked(g)
    assert frozenset(("Bread", "Sourdough again")) in linked(g)
    assert g["edges"][0]["l"][0]["a"]["f"] == "notes.docx"


def test_markdown_sections_skip_code_comments_and_a_changed_file_falls_back(tmp_path):
    f = tmp_path / "md"
    f.mkdir()
    body = (f"# Notes\n\n## Certificates\n\n{text('cert')}\n\n```bash\n# install the tools\n```\n\n"
            f"## Bread\n\n{text('bread')}\n\n## Garden\n\n{text('garden')}\n\n## Renewal\n\n{text('cert', 2)}\n")
    (f / "notes.md").write_text(body, encoding="utf-8")
    Redstring(f).index()
    g = data(Redstring(f, read_only=True).map(tmp_path / "m.html").path.read_text(encoding="utf-8"))
    assert g["unit"] == "section" and "install the tools" not in names(g).values() and g["title"] == "Notes"
    assert {"Certificates", "Bread", "Garden", "Renewal"} <= set(names(g).values())
    assert frozenset(("Certificates", "Renewal")) in linked(g)
    (f / "notes.md").write_text("Rewritten since it was indexed.\n" + body, encoding="utf-8")
    g = data(Redstring(f, read_only=True).map(tmp_path / "m2.html").path.read_text(encoding="utf-8"))
    assert list(names(g).values()) == ["Notes"]  # lines no longer match the index: one card


# -- untrusted text, no network ------------------------------------------------------------------------------------
class Tags(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags = []

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)


def test_document_text_shows_as_plain_text(tmp_path):
    f = tmp_path / "evil"
    f.mkdir()
    head = "Notes </script><b>x</b>"
    bad = '</script><script>alert(1)</script><img src=x onerror="alert(2)"> <!-- &amp; <b>bold</b>'
    cert = " ".join(TOPICS["cert"][:2])  # short: each passage is shown whole when the link is opened
    (f / "a.md").write_text(f"# {head}\n\n{bad} {cert}\n", encoding="utf-8")
    (f / "b.md").write_text(f"# Other\n\n{bad} {cert}\n", encoding="utf-8")
    (f / "c.md").write_text(f"# Bread\n\n{text('bread', rounds=1)}\n", encoding="utf-8")
    Redstring(f).index()
    page = Redstring(f, read_only=True).map(tmp_path / "m.html").path.read_text(encoding="utf-8")
    assert_only_template_tags(page)
    g = data(page)
    assert any(head in n["n"] for n in g["nodes"])  # titles: the same text, as text
    (edge,) = [e for e in g["edges"] if {names(g)[e["a"]], names(g)[e["b"]]} == {"a.md", "b.md"}]
    opened = [s["x"] for pair in edge["l"] for s in (pair["a"], pair["b"])]  # what clicking the link shows
    assert len(opened) == 2 and all(bad in x for x in opened)  # excerpts: the same text, as text


def assert_only_template_tags(page: str):
    assert page.count("<script") == 1 and page.count("</script") == 1 and "<!--" not in page
    p = Tags()
    p.feed(page)
    assert set(p.tags) <= {"html", "head", "meta", "title", "style", "body", "svg", "g", "aside", "h1", "p", "input",
                           "label", "div", "script"}  # nothing from the documents became a tag


def test_any_text_in_the_page_data_stays_text():
    bad = '</script><script>alert(1)</script><img src=x onerror="alert(2)"> <!-- &amp; <b>b</b>\u2028'
    side = {"d": 1, "f": f"{bad}.md", "w": "lines 1-2", "x": bad}
    g = {"title": bad, "unit": "document", "note": bad, "total": 2, "passages": 2,
         "nodes": [{"id": 1, "n": bad, "p": f"{bad}.md", "c": 1}, {"id": 2, "n": "b", "p": "b.md", "c": 1}],
         "edges": [{"a": 1, "b": 2, "s": 0.9, "n": 1, "l": [{"s": 0.9, "a": side, "b": {**side, "d": 2}, "w": [bad]}]}]}
    page = docmap.render(g)
    assert_only_template_tags(page)
    assert data(page) == g


def test_script_json_escapes_what_could_end_the_script():
    s = docmap.script_json({"x": "</script><!--&\u2028\u2029"})
    assert not set("<>&\u2028\u2029") & set(s) and json.loads(s) == {"x": "</script><!--&\u2028\u2029"}


def test_page_makes_no_network_requests():
    page = docmap.TEMPLATE.read_text(encoding="utf-8")
    assert "default-src 'none'" in page  # the browser blocks any request, even one added later
    assert re.findall(r"https?://[^\s'\"]+", page) == ["http://www.w3.org/2000/svg"]  # the SVG namespace, not a fetch
    for word in ("src=", "href=", "url(", "@import", "fetch(", "XMLHttpRequest", "WebSocket", "EventSource",
                 "sendBeacon", "import(", "<link", "<img", "<iframe"):
        assert word not in page, word


# -- the similarity computation ------------------------------------------------------------------------------------
def brute_nearest(X, node, doc, ordn, pos):
    S = X @ X.T
    S[node[:, None] == node[None, :]] = -np.inf
    if pos is not None:
        near = (np.abs(ordn[:, None] - ordn[None, :]) <= docmap.NEIGHBOURS) | (np.abs(pos[:, None] - pos[None, :]) <= 1)
        S[(doc[:, None] == doc[None, :]) & near] = -np.inf
    return [set(np.argsort(-row, kind="stable")[:docmap.K]) for row in S]


@pytest.mark.parametrize("single", [False, True])
def test_blocks_give_the_same_neighbours_as_the_full_matrix(single):
    rng = np.random.default_rng(7)
    X = rng.standard_normal((60, 8)).astype(np.float32)
    X /= np.linalg.norm(X, axis=1, keepdims=True)
    node = rng.integers(0, 6, 60)
    doc, ordn, pos = node // 3, np.arange(60), node if single else None
    top, sim = docmap.nearest(X, node, doc, ordn, pos, block_bytes=4 * 60 * 7)  # 7 rows per block
    assert [set(t) for t in top] == brute_nearest(X, node, doc, ordn, pos)
    assert np.allclose(np.sort(sim, axis=1), np.sort(np.take_along_axis(X @ X.T, top, axis=1), axis=1))


def test_neighbouring_passages_and_consecutive_cards_are_never_nearest():
    X = np.repeat(np.eye(4, dtype=np.float32), 5, axis=0)  # runs of identical passages
    node = np.arange(20)  # every passage its own card, cards far apart
    top, sim = docmap.nearest(X, node, np.zeros(20, int), np.arange(20), pos=node * 10)
    for i, row in enumerate(top):
        assert all(abs(int(j) - i) > docmap.NEIGHBOURS for j, s in zip(row, sim[i]) if s > -np.inf)
    node = np.arange(20) // 2  # two passages a card, passages far apart
    top, sim = docmap.nearest(X, node, np.zeros(20, int), np.arange(20) * 10, pos=node)
    for i, row in enumerate(top):
        assert all(abs(node[j] - node[i]) > 1 for j, s in zip(row, sim[i]) if s > -np.inf)


def test_an_opened_link_shows_each_passage_once():
    pairs = [(0.9, 1, 2), (0.8, 1, 3), (0.7, 4, 2), (0.6, 4, 5), (0.5, 6, 7), (0.4, 8, 9)]
    assert docmap.distinct(pairs) == [(0.9, 1, 2), (0.6, 4, 5), (0.5, 6, 7)]


def test_ellipsis_only_where_text_was_cut():
    assert docmap.excerpt("A whole passage.", []) == "A whole passage."
    assert docmap.excerpt("A middle passage.", [], before=True, after=True) == "… A middle passage. …"
    long = " ".join(f"word{i}" for i in range(200))
    assert docmap.excerpt(long, []).endswith(" …") and not docmap.excerpt(long, []).startswith("…")
    assert docmap.excerpt(long, ["word150"]).startswith("… ")
    assert "b.append('…')" not in docmap.TEMPLATE.read_text(encoding="utf-8")  # the page adds none of its own


def test_mutual_pairs_and_three_links_per_card():
    top = np.array([[1], [0], [0], [2]])
    sim = np.array([[0.9], [0.9], [0.8], [0.7]], np.float32)
    assert docmap.mutual_pairs(top, sim, 0.5) == [(pytest.approx(0.9), 0, 1)]  # 2->0 is not returned by 0
    pairs = [(0.9 - k / 100, 0, k) for k in range(1, 6)]  # card 0 linked to five cards
    kept = docmap.links(pairs, list(range(6)))
    assert set(kept) == {(0, 1), (0, 2), (0, 3), (0, 4), (0, 5)}  # 0 keeps three, but each other card keeps its one
    assert kept[(0, 1)][0] == pytest.approx(0.89)
