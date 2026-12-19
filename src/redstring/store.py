"""One SQLite file per indexed folder: documents, chunks with float32 embeddings, entities and claims."""
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from redstring import segment, vector

SCHEMA_VERSION = "2"  # 2: chunks.page_start / page_end, documents.page_labels (PDF pages); 1 is migrated on open
SCHEMA_2_COLUMNS = {"chunks": ("page_start INTEGER", "page_end INTEGER"), "documents": ("page_labels TEXT",)}
SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS documents (
  id INTEGER PRIMARY KEY, path TEXT UNIQUE NOT NULL, sha256 TEXT NOT NULL, n_chars INTEGER, n_words INTEGER,
  title TEXT, source TEXT, date TEXT, metadata_from TEXT, body_offset INTEGER, body_line INTEGER,
  indexed_at TEXT, extracted_at TEXT, page_labels TEXT);
CREATE TABLE IF NOT EXISTS chunks (
  id INTEGER PRIMARY KEY, doc_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE, ord INTEGER,
  text TEXT NOT NULL, char_start INTEGER, char_end INTEGER, line_start INTEGER, line_end INTEGER,
  embedding BLOB NOT NULL, page_start INTEGER, page_end INTEGER);
CREATE INDEX IF NOT EXISTS chunks_doc ON chunks(doc_id);
CREATE TABLE IF NOT EXISTS entities (id INTEGER PRIMARY KEY, name TEXT NOT NULL, norm TEXT UNIQUE NOT NULL, type TEXT);
CREATE TABLE IF NOT EXISTS claims (
  id INTEGER PRIMARY KEY, doc_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
  subject_id INTEGER REFERENCES entities(id), relation TEXT NOT NULL, object_id INTEGER REFERENCES entities(id),
  object_text TEXT, status TEXT, evidence TEXT, evidence_start INTEGER, evidence_end INTEGER,
  grounding_distance TEXT, properties TEXT, prompt_version TEXT, model TEXT);
CREATE INDEX IF NOT EXISTS claims_doc ON claims(doc_id);
"""
SETTINGS = {"schema_version": SCHEMA_VERSION, "embedding_model": vector.MODEL, "embedding_dim": str(vector.DIM),
            "chunk_words": str(vector.CHUNK_WORDS), "chunk_overlap": str(vector.OVERLAP)}


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Store:
    def __init__(self, path: Path, create: bool = False, chunker: str | None = None, read_only: bool = False):
        """chunker: the one asked for (None = whatever the index has). A new index records it (default words-v1);
        an index without the key was built before Phase 5 and is words-v1.
        read_only: an existing, current index only (no table creation, no migration); every write raises. The
        connection may be used from several threads; the caller serialises access (redstring.tools holds a lock)."""
        self.path = Path(path)
        if (read_only or not create) and not self.path.exists():
            raise FileNotFoundError(f"No index at {self.path}. Run: redstring index <folder>")
        if read_only:
            self.db = sqlite3.connect(self.path, check_same_thread=False)
            self.db.row_factory = sqlite3.Row
            self._check_current()
            self.db.execute("PRAGMA query_only = ON")
            stored = {r["key"]: r["value"] for r in self.db.execute("SELECT key, value FROM meta")}
            self._check_settings(stored, chunker)
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(self.path)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys = ON")
        self.db.execute("PRAGMA journal_mode = WAL")
        self.db.executescript(SCHEMA)
        stored = {r["key"]: r["value"] for r in self.db.execute("SELECT key, value FROM meta")}
        if stored.get("schema_version") in ("1", "2"):  # 2: an index migrated before documents.page_labels existed
            self._migrate_to_2()
            stored["schema_version"] = "2"
        if not stored:
            self.db.executemany("INSERT INTO meta VALUES (?, ?)",
                                [*SETTINGS.items(), ("chunker", chunker or segment.DEFAULT)])
            self.db.commit()
            stored = {**SETTINGS, "chunker": chunker or segment.DEFAULT}
        self._check_settings(stored, chunker)

    def _check_settings(self, stored: dict, chunker: str | None):
        if any(stored.get(k) != v for k, v in SETTINGS.items()):
            diff = {k: (stored.get(k), v) for k, v in SETTINGS.items() if stored.get(k) != v}
            raise RuntimeError(f"{self.path} was built with other settings {diff}; delete it and index again")
        self.chunker = stored.get("chunker", "words-v1")
        if chunker and chunker != self.chunker:
            raise RuntimeError(f"{self.path} was built with chunker {self.chunker}, not {chunker}; delete it and index "
                               f"again, or use --db for a second index")
        self._index = None

    def _check_current(self):
        """Read-only open: the index must not need the schema-2 migration (that would be a write)."""
        tables = {r["name"] for r in self.db.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        have = {t: {r["name"] for r in self.db.execute(f"PRAGMA table_info({t})")} for t in SCHEMA_2_COLUMNS}
        version = (self.db.execute("SELECT value FROM meta WHERE key = 'schema_version'").fetchone()
                   if "meta" in tables else None)
        if not {"meta", "documents", "chunks", "entities", "claims"} <= tables or version is None:
            raise RuntimeError(f"{self.path} is not a Redstring index. Run: redstring index <folder>")
        if version[0] != SCHEMA_VERSION or any(c.split()[0] not in have[t] for t, cs in SCHEMA_2_COLUMNS.items()
                                               for c in cs):
            raise RuntimeError(f"{self.path} was built by an older Redstring (index schema {version[0]}). Run "
                               f'"redstring index <folder>" once with this version to upgrade it, then restart.')

    def _migrate_to_2(self):
        """Forward only: the nullable schema-2 columns (existing rows stay NULL); a no-op when they exist. Versions
        before 2 refuse the migrated index ("built with other settings")."""
        with self.db:
            for table, cols in SCHEMA_2_COLUMNS.items():
                have = {r["name"] for r in self.db.execute(f"PRAGMA table_info({table})")}
                for col in cols:
                    if col.split()[0] not in have:
                        self.db.execute(f"ALTER TABLE {table} ADD COLUMN {col}")
            self.db.execute("UPDATE meta SET value = '2' WHERE key = 'schema_version' AND value != '2'")

    def close(self):
        self.db.close()

    # documents ------------------------------------------------------------------------------------------------
    def fingerprints(self) -> dict[str, str]:
        return {r["path"]: r["sha256"] for r in self.db.execute("SELECT path, sha256 FROM documents")}

    def put_document(self, doc: dict, vecs: np.ndarray):
        """Insert or replace one document with its chunks (one transaction per call is the caller's job)."""
        self.db.execute("DELETE FROM documents WHERE path = ?", (doc["path"],))  # cascades to chunks and claims
        cur = self.db.execute(
            "INSERT INTO documents (path, sha256, n_chars, n_words, title, source, date, metadata_from, body_offset,"
            " body_line, indexed_at, page_labels) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (doc["path"], doc["sha256"], doc["n_chars"], doc["n_words"], doc["title"], doc["source"], doc["date"],
             json.dumps(doc["metadata_from"]), doc["body_offset"], doc["body_line"], now(),
             json.dumps(doc["page_labels"]) if doc.get("page_labels") else None))
        self.db.executemany(
            "INSERT INTO chunks (doc_id, ord, text, char_start, char_end, line_start, line_end, embedding, page_start,"
            " page_end) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [(cur.lastrowid, c["ord"], c["text"], c["char_start"], c["char_end"], c["line_start"], c["line_end"],
              np.asarray(v, dtype=np.float32).tobytes(), c.get("page_start"), c.get("page_end"))
             for c, v in zip(doc["chunks"], vecs, strict=True)])
        self._index = None

    def delete_documents(self, paths: list[str]):
        self.db.executemany("DELETE FROM documents WHERE path = ?", [(p,) for p in paths])
        self._index = None

    def commit(self, changed: bool = False):
        """changed: documents or chunks changed; moves the change marker readers poll (Store.marker)."""
        if changed:
            stamp = datetime.now(timezone.utc).isoformat(timespec="microseconds")
            self.db.execute("INSERT OR REPLACE INTO meta (key, value) VALUES ('last_indexed_at', ?)", (stamp,))
        self.db.commit()

    def marker(self) -> tuple:
        """(document count, last_indexed_at): moves whenever index commits a change, also from another process."""
        return tuple(self.db.execute("SELECT (SELECT COUNT(*) FROM documents),"
                                     " (SELECT value FROM meta WHERE key = 'last_indexed_at')").fetchone())

    def documents(self) -> list[dict]:
        return [dict(r) | {"chunks": r["n_chunks"]} for r in self.db.execute(
            "SELECT d.id, d.path, d.title, d.source, d.date, d.n_words, d.metadata_from, d.extracted_at,"
            " (SELECT COUNT(*) FROM chunks c WHERE c.doc_id = d.id) AS n_chunks FROM documents d ORDER BY d.path")]

    def chunks(self, path: str) -> list[dict]:
        return [dict(r) for r in self.db.execute(
            "SELECT c.ord, c.line_start, c.line_end, c.char_start, c.char_end, c.page_start, c.page_end, c.text"
            " FROM chunks c"
            " JOIN documents d ON d.id = c.doc_id WHERE d.path = ? ORDER BY c.ord", (path,))]

    # claims ---------------------------------------------------------------------------------------------------
    def entities(self, top: int | None = None) -> list[dict]:
        """Entities by number of claims they take part in."""
        return [dict(r) for r in self.db.execute(
            "SELECT e.name, e.type, COUNT(*) AS claims FROM entities e JOIN claims c"
            " ON c.subject_id = e.id OR c.object_id = e.id GROUP BY e.id ORDER BY claims DESC, e.name LIMIT ?",
            (top or -1,))]

    def claims(self, path: str | None = None) -> list[dict]:
        sql = ("SELECT d.path, s.name AS subject, c.relation, o.name AS object, c.object_text, c.status,"
               " c.properties, c.evidence, c.evidence_start, c.evidence_end, c.grounding_distance FROM claims c"
               " JOIN documents d ON d.id = c.doc_id LEFT JOIN entities s ON s.id = c.subject_id"
               " LEFT JOIN entities o ON o.id = c.object_id")
        args = ()
        if path:
            sql, args = sql + " WHERE d.path = ?", (path,)
        return [dict(r) | {"properties": json.loads(r["properties"] or "{}")}
                for r in self.db.execute(sql + " ORDER BY d.path, c.evidence_start", args)]

    # search index ---------------------------------------------------------------------------------------------
    def index(self) -> tuple[list[dict], np.ndarray]:
        """All chunks (document path order, then chunk order) with their metadata, and the (n, DIM) vectors."""
        if self._index is None:
            rows = self.db.execute(
                "SELECT c.id, c.doc_id, c.text, c.char_start, c.char_end, c.line_start, c.line_end, c.embedding,"
                " c.page_start, c.page_end, d.page_labels, d.path, d.title, d.source, d.date FROM chunks c JOIN documents d ON d.id = c.doc_id"
                " ORDER BY d.path, c.ord").fetchall()
            vecs = np.frombuffer(b"".join(r["embedding"] for r in rows), dtype=np.float32).reshape(len(rows), vector.DIM)
            chunks = [{k: r[k] for k in r.keys() if k != "embedding"} for r in rows]
            self._index = chunks, vecs
        return self._index

    # stats ----------------------------------------------------------------------------------------------------
    def stats(self) -> dict:
        one = lambda sql: self.db.execute(sql).fetchone()[0]  # noqa: E731
        docs = self.documents()
        coverage = {}
        for f in ("title", "source", "date"):
            origins = [json.loads(d["metadata_from"] or "{}").get(f, "none") for d in docs]
            coverage[f] = {o: origins.count(o) for o in sorted(set(origins))}
        dates = sorted(d["date"][:10] for d in docs if d["date"])
        sources: dict[str, int] = {}
        for d in docs:
            if d["source"]:
                sources[d["source"]] = sources.get(d["source"], 0) + 1
        return {"store": str(self.path), "bytes": self.path.stat().st_size, "documents": len(docs),
                "chunks": one("SELECT COUNT(*) FROM chunks"), "words": sum(d["n_words"] or 0 for d in docs),
                "metadata": coverage, "date_range": [dates[0], dates[-1]] if dates else None,
                "sources": dict(sorted(sources.items(), key=lambda kv: -kv[1])),
                "entities": one("SELECT COUNT(*) FROM entities WHERE id IN (SELECT subject_id FROM claims"
                                " UNION SELECT object_id FROM claims)"), "claims": one("SELECT COUNT(*) FROM claims"),
                "extracted_documents": one("SELECT COUNT(*) FROM documents WHERE extracted_at IS NOT NULL")}
