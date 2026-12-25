"""redstring map with the real embedding model (skipped when it is not installed or cannot be loaded): the example
notes link, unrelated short files do not, near-identical files do."""
import json
import re
import shutil
import socket
from pathlib import Path

import pytest

from redstring import llm, vector
from redstring.api import Redstring

NOTES = Path(__file__).parents[1] / "examples" / "notes"


@pytest.fixture(scope="module", autouse=True)
def model():
    pytest.importorskip("fastembed")
    try:
        vector.embed_passages(["a test sentence"])
    except Exception as e:  # not downloaded and no network, or a broken install
        pytest.skip(f"embedding model not available: {type(e).__name__}")


def map_of(folder: Path, out: Path, monkeypatch) -> tuple[set, str]:
    Redstring(folder).index()
    monkeypatch.setattr(llm, "complete", lambda *a, **kw: pytest.fail("map called an LLM"))
    monkeypatch.setattr(socket.socket, "connect", lambda *a, **kw: pytest.fail("map opened a connection"))
    page = Redstring(folder, read_only=True).map(out).path.read_text(encoding="utf-8")
    g = json.loads(re.search(r"const G=(.*?);\nconst \$", page, re.S)[1])
    names = {n["id"]: n["p"] for n in g["nodes"]}
    return {frozenset((names[e["a"]], names[e["b"]])) for e in g["edges"]}, page


def test_example_notes_link(tmp_path, monkeypatch):
    f = shutil.copytree(NOTES, tmp_path / "notes", ignore=shutil.ignore_patterns(".redstring"))
    links, _ = map_of(f, tmp_path / "m.html", monkeypatch)
    assert frozenset(("meetings/vendor-call.md", "ops-log.txt")) in links  # both about Acme's late shipments


def test_unrelated_short_files_do_not_link(tmp_path, monkeypatch):
    f = tmp_path / "mixed"
    f.mkdir()
    for name, t in {
        "bread": "Sourdough bread rises slowly because wild yeast ferments the dough overnight. Bake it in a hot oven "
                 "with steam for a crisp crust.",
        "tides": "Ocean tides follow the pull of the moon. Spring tides come at new and full moon, neap tides at the "
                 "quarter moons.",
        "chess": "In chess, castling moves the king two squares toward a rook and puts the rook on the other side of "
                 "the king.",
        "tax": "Quarterly VAT returns are due one month after the end of each quarter, with payment on the same day.",
        "knee": "After knee surgery, physiotherapy starts with gentle bending exercises and short walks with crutches.",
    }.items():
        (f / f"{name}.txt").write_text(t + "\n", encoding="utf-8")
    links, page = map_of(f, tmp_path / "m.html", monkeypatch)
    assert links == set() and "No strong links found." in page


def test_near_identical_files_link(tmp_path, monkeypatch):
    f = tmp_path / "copies"
    f.mkdir()
    (f / "a.md").write_text("# Release checklist\n\nRun the full tests, build the wheel, install it in a clean "
                            "environment and try the main command before tagging.\n", encoding="utf-8")
    (f / "b.md").write_text("# Release checklist (copy)\n\nRun the full tests, build the wheel, install it in a clean "
                            "environment and try the main command before you tag.\n", encoding="utf-8")
    (f / "tides.txt").write_text("Ocean tides follow the pull of the moon. Spring tides come at new and full moon, "
                                 "neap tides at the quarter moons.\n", encoding="utf-8")
    links, _ = map_of(f, tmp_path / "m.html", monkeypatch)
    assert links == {frozenset(("a.md", "b.md"))}
