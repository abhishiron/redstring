"""Public Python API: Redstring(folder).index() / .ask() / .extract() / .stats(). The CLI is a thin layer over this."""
import os
import stat
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from redstring import llm, loaders, profiles, vector
from redstring.answer import CONTEXT_TOKENS
from redstring.ask import Answer, Searcher, ask
from redstring.ingest import IGNORE_FILE, OUTSIDE, load_sidecar, read_document, rel_path, scan
from redstring.store import Store

STORE_DIR = ".redstring"
DB_NAME = "redstring.db"
EMBED_BATCH = 2048  # chunks embedded and written per transaction


@dataclass
class IndexReport:
    added: list[str] = field(default_factory=list)
    updated: list[str] = field(default_factory=list)
    removed: list[str] = field(default_factory=list)
    unchanged: int = 0
    skipped: list[tuple[str, str]] = field(default_factory=list)  # (path, reason)
    warnings: list[str] = field(default_factory=list)
    chunks: int = 0  # in the store after indexing
    ignored: list[str] = field(default_factory=list)  # matched by .redstringignore
    chunker: str = "words-v1"


def _why(e: Exception) -> str:
    return f"{type(e).__name__}: {str(e)[:200]}"


def _embed_group(docs: list[dict], batch_size: int) -> list[tuple[dict, np.ndarray | Exception]]:
    """Vectors per document: one embedding call for the group; if it fails, one call per document, so only the
    failing documents are lost (the others get what the group call would have given them)."""
    texts = [[vector.embed_text({**c, "source": d["source"], "title": d["title"]}) for c in d["chunks"]] for d in docs]
    try:
        vecs = vector.embed_passages([t for ts in texts for t in ts], batch_size=batch_size)
    except MemoryError:
        raise
    except Exception:
        out = []
        for d, ts in zip(docs, texts):
            try:
                out.append((d, vector.embed_passages(ts, batch_size=batch_size)))
            except MemoryError:
                raise
            except Exception as e:
                out.append((d, e))
        return out
    out, pos = [], 0
    for d, ts in zip(docs, texts):
        out.append((d, vecs[pos:pos + len(ts)]))
        pos += len(ts)
    return out


class IndexLocked(RuntimeError):
    """Another process holds the index's write lock."""


@contextmanager
def write_lock(path: Path):
    """Exclusive, non-blocking OS lock on `path` (one writer per index across processes); released by the OS if the
    process dies, so a crash leaves no stale lock. Raises IndexLocked if held."""
    f = open(path, "a+b")
    try:
        if os.name == "nt":
            import msvcrt
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        f.close()
        raise IndexLocked(f"Another Redstring process is indexing this folder ({path.parent}); try again when it "
                          "has finished") from None
    try:
        yield
    finally:
        if os.name == "nt":
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
        f.close()


SKIP_DIRS = {"node_modules", "__pycache__", "site-packages"}


def _is_link(e: os.DirEntry) -> bool:
    """Symlink, or on Windows any reparse point (junctions are not symlinks to Python 3.11)."""
    return e.is_symlink() or (os.name == "nt" and bool(
        getattr(e.stat(follow_symlinks=False), "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT))


def indexes_below(root: Path, depth: int = 3, budget: int = 2000) -> list[Path]:
    """Folders at most `depth` levels below `root` that hold an index, sorted. Hidden folders (the index's own
    .redstring is checked directly), node_modules and virtual environments are skipped and links never followed;
    the look stops after `budget` folders so a large tree stays fast."""
    found, level = [], [root]
    for _ in range(depth):
        below = []
        for d in level:
            try:
                entries = sorted(os.scandir(d), key=lambda e: e.name)
            except OSError:
                continue
            for e in entries:
                if e.name.startswith(".") or e.name in SKIP_DIRS or not e.is_dir(follow_symlinks=False) or _is_link(e):
                    continue
                p = Path(e.path)
                if (p / "pyvenv.cfg").exists() or (p / "conda-meta").is_dir():
                    continue
                if (p / STORE_DIR / DB_NAME).is_file():
                    found.append(p)
                budget -= 1
                if budget <= 0:
                    return sorted(found)
                below.append(p)
        level = below
    return sorted(found)


def not_found(here: Path) -> str:
    """The "no index" message, pointing at indexes in subfolders when there are any."""
    msg = "No Redstring index here or in a parent folder."
    found = [p.relative_to(here).as_posix() for p in indexes_below(here)]
    if len(found) == 1:
        return f'{msg} Found one in {found[0]}. Run: cd "{found[0]}"'
    if found:
        more = f" and {len(found) - 3} more" if len(found) > 3 else ""
        return f"{msg} Found {len(found)} in subfolders: {', '.join(found[:3])}{more}. Run: cd \"<one of them>\""
    return f"{msg} Run: redstring index <folder>"


def find_db(start: Path | None = None) -> Path:
    """REDSTRING_DB, else the nearest .redstring/redstring.db in the current directory or a parent."""
    if os.environ.get("REDSTRING_DB"):
        return Path(os.environ["REDSTRING_DB"]).expanduser()
    here = (start or Path.cwd()).resolve()
    for d in (here, *here.parents):
        if (d / STORE_DIR / DB_NAME).exists():
            return d / STORE_DIR / DB_NAME
    raise FileNotFoundError(not_found(here))


class Redstring:
    """A folder of .md / .txt (and .pdf / .docx with the extras) files and its index at <folder>/.redstring/redstring.db (or `db`)."""

    def __init__(self, folder: str | Path | None = None, db: str | Path | None = None, provider: str | None = None,
                 model: str | None = None, chunker: str | None = None, read_only: bool = False):
        """provider: wandb | groq | openrouter | custom (default: REDSTRING_PROVIDER, else the first preset whose
        key is set). Keys are read from the environment only. chunker: words-v1 (default for a new index) or
        sentences-v2; an existing index keeps the chunker it was built with (asking for another one is an error).
        read_only: open an existing index without writing to it (the MCP server); index() and extract() then fail."""
        self.provider, self.model, self.chunker, self.read_only = provider, model, chunker, read_only
        if folder is None and db is None:
            db = find_db()
        folder = Path(folder).expanduser() if folder is not None else None  # PowerShell passes ~ through as typed
        self.db_path = Path(db).expanduser() if db else folder / STORE_DIR / DB_NAME
        self.folder = folder if folder is not None else (
            self.db_path.parent.parent if self.db_path.parent.name == STORE_DIR else Path.cwd())
        self.cache_dir = Path(os.environ.get("REDSTRING_CACHE") or self.db_path.parent / "cache")
        self._store: Store | None = None
        self._searcher: Searcher | None = None

    def store(self, create: bool = False) -> Store:
        if self._store is None:
            self._store = Store(self.db_path, create=create, chunker=self.chunker, read_only=self.read_only)
        return self._store

    def close(self):
        if self._store:
            self._store.close()
            self._store = None

    def index(self, progress=None, embed_batch_size: int = vector.EMBED_BATCH_SIZE) -> IndexReport:
        """Add new and changed files, drop deleted ones. Embeds locally; no API calls.
        progress(done_chunks, total_chunks) is called after each written batch. embed_batch_size: texts per embedding
        call (memory: larger batches of long chunks need much more RAM; vectors are the same).
        A file that cannot be read or embedded is skipped with a reason and the run goes on; if it was indexed before,
        its previous version is kept."""
        if self.read_only:
            raise RuntimeError("This index was opened read-only")
        if not self.folder.is_dir():
            raise NotADirectoryError(f"Folder not found: {self.folder.resolve()}")
        store = self.init_store()
        with write_lock(self.db_path.with_name(self.db_path.name + ".lock")):
            return self._index(store, progress, embed_batch_size)

    def init_store(self) -> Store:
        """The writable store, created (empty) if missing, with .redstring/.gitignore."""
        store = self.store(create=True)
        if self.db_path.parent.name == STORE_DIR:  # never write a catch-all .gitignore into a folder the user chose
            gi = self.db_path.parent / ".gitignore"
            if not gi.exists():
                gi.write_text("*\n", encoding="utf-8")
        return store

    def _index(self, store: Store, progress, embed_batch_size: int) -> IndexReport:
        report, old, seen, todo, outside = IndexReport(), store.fingerprints(), set(), [], []
        sidecar = load_sidecar(self.folder)
        files = scan(self.folder, report.ignored, outside)
        report.skipped += [(path, OUTSIDE) for path in outside]  # if indexed before, also in report.removed
        for f in files:
            path = rel_path(f, self.folder)
            try:
                doc = read_document(f, self.folder, sidecar, store.chunker)
            except UnicodeDecodeError:
                report.skipped.append((path, "not UTF-8"))
                continue
            except (loaders.MissingExtra, loaders.Unreadable) as e:  # a PDF / DOCX: listed, not indexed
                report.skipped.append((path, str(e)))
                continue
            except MemoryError:
                raise
            except Exception as e:  # one bad file must not abort the run
                if path in old:
                    seen.add(path)  # keep the stored version, don't remove it
                    report.skipped.append((path, f"re-read failed, kept previous version: {_why(e)}"))
                else:
                    report.skipped.append((path, f"error: {_why(e)}"))
                continue
            seen.add(path)
            report.warnings += [f"{path}: {w}" for w in doc["warnings"]]
            if old.get(path) == doc["sha256"]:
                report.unchanged += 1
                continue
            (report.updated if path in old else report.added).append(path)
            todo.append(doc)
        report.removed = sorted(set(old) - seen)
        store.delete_documents(report.removed)
        store.commit(changed=bool(report.removed))
        total, done, batch = sum(len(d["chunks"]) for d in todo), 0, []
        if progress and total:
            progress(0, total)
        for i, doc in enumerate(todo):
            batch.append(doc)
            if sum(len(d["chunks"]) for d in batch) >= EMBED_BATCH or i == len(todo) - 1:
                for d, vecs in _embed_group(batch, embed_batch_size):
                    if isinstance(vecs, Exception):  # not stored; a previous version, if any, stays
                        (report.updated if d["path"] in old else report.added).remove(d["path"])
                        why = f"error while embedding: {_why(vecs)}"
                        report.skipped.append((d["path"], f"re-read failed, kept previous version: {why}"
                                               if d["path"] in old else why))
                    else:
                        store.put_document(d, vecs)
                store.commit(changed=True)
                done += sum(len(d["chunks"]) for d in batch)
                batch = []
                if progress:
                    progress(done, total)
        self._searcher = None
        report.chunks, report.chunker = store.stats()["chunks"], store.chunker
        return report

    def searcher(self) -> Searcher:
        if self._searcher is None:
            st = self.store()
            self._searcher = Searcher(*st.index(), keyword=st.keyword if st.fts else None)
        return self._searcher

    def ask(self, question: str, style: str = "answer", provider: str | None = None, model: str | None = None,
            budget: int = CONTEXT_TOKENS, decompose_prompt: str | None = None, profile: str = profiles.DEFAULT,
            verify_llm: bool = False, **settings) -> Answer:
        """Two LLM calls (decomposition, answer), both cached. style "answer": prose with [n] citations;
        "label": the short-label benchmark mode (Yes / No / a name / Insufficient information.).
        profile: "v0.5" (default, v0.1 + hybrid ranking), "v0.1" (the v0.1.0 behaviour) or "v0.2" (Phase 5 fixes);
        single settings can be overridden
        by name (redstring.profiles). verify_llm: a third call checking citations the local check cannot judge.
        decompose_prompt "v2" is the frozen benchmark prompt (news outlets, 2023), for reproduction only."""
        provider, model = llm.resolve(provider or self.provider, model or self.model)
        return ask(self.searcher(), question, provider, model, style=style, budget=budget,
                   decompose_prompt=decompose_prompt, cache_dir=self.cache_dir, profile=profile,
                   verify_llm=verify_llm, **settings)

    def extract(self, estimate_only: bool = False, schema: str = "news", provider: str | None = None,
                model: str | None = None, workers: int = 4, progress=None):
        """Optional claim extraction (costs tokens). estimate_only=True returns an Estimate and calls nothing; the
        API does not ask for confirmation (the CLI does). Returns an ExtractReport."""
        from redstring import extract_folder
        if self.read_only and not estimate_only:
            raise RuntimeError("This index was opened read-only")
        provider, model = llm.resolve(provider or self.provider, model or self.model)
        if estimate_only:
            return extract_folder.estimate(self.store(), self.folder, model, schema)
        return extract_folder.run(self.store(), self.folder, provider, model, schema, workers, self.cache_dir, progress)

    def map(self, out: str | Path, force: bool = False):
        """Write one offline HTML page of how the documents connect (redstring map) and return a docmap.MapReport.
        Reads the index only: no API key, no network. An existing file is replaced only with force."""
        from redstring import docmap
        return docmap.write(self, Path(out).expanduser(), force)

    def entities(self, top: int | None = None) -> list[dict]:
        return self.store().entities(top)

    def claims(self, path: str | None = None) -> list[dict]:
        return self.store().claims(path)

    def stats(self) -> dict:
        s = self.store().stats()
        s["cache_replies"] = len(list(self.cache_dir.glob("*.json"))) if self.cache_dir.is_dir() else 0
        s["chunker"] = self.store().chunker
        ignored: list[str] = []
        if self.folder.is_dir() and (self.folder / IGNORE_FILE).exists():
            scan(self.folder, ignored)
        s["ignored"] = len(ignored)
        return s

    def documents(self) -> list[dict]:
        return self.store().documents()

    def chunks(self, path: str) -> list[dict]:
        return self.store().chunks(path)
