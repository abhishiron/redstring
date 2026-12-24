"""Background incremental indexing of one folder for the MCP server: the normal Redstring.index in a thread, with its
own writable connection. At most one run at a time in this process; across processes the index's write lock decides
(IndexLocked -> state "other process"). A failure is recorded, never raised: the server keeps answering."""
import sys
import threading
import traceback
from pathlib import Path

from redstring import profiles
from redstring.api import IndexLocked, IndexReport, Redstring, write_lock
from redstring.tools import Tools


class Indexer:
    def __init__(self, folder: Path, db_path: Path, on_done=None):
        self.folder, self.db_path, self.on_done = Path(folder), Path(db_path), on_done
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._state: dict | None = None  # None = idle / finished
        self.report: IndexReport | None = None  # of the last finished run

    def start(self) -> bool:
        """Start a run unless one is running. False if one already runs."""
        with self._lock:
            if self._thread and self._thread.is_alive():
                return False
            self._state = {"state": "scanning", "done": 0, "total": None}
            self._thread = threading.Thread(target=self._run, name="redstring-indexer", daemon=True)
            self._thread.start()
            return True

    def wait(self, timeout: float | None = None) -> bool:
        """True when no run is going on (after waiting up to `timeout` seconds)."""
        t = self._thread
        if t:
            t.join(timeout)
        return not (t and t.is_alive())

    def status(self) -> dict | None:
        """{state, ...} while a run is going on, it failed, or another process holds the lock; None otherwise."""
        with self._lock:
            state = self._state
        if state and state["state"] == "other process" and self._lock_free():
            with self._lock:
                if self._state is state:
                    self._state = None
            return None
        return dict(state) if state else None

    def _lock_free(self) -> bool:
        try:
            with write_lock(self._lock_path()):
                return True
        except IndexLocked:
            return False

    def _lock_path(self) -> Path:
        return self.db_path.with_name(self.db_path.name + ".lock")

    def _progress(self, done: int, total: int):
        with self._lock:
            self._state = {"state": "embedding", "done": done, "total": total}

    def _run(self):
        rs = None
        try:
            rs = Redstring(self.folder, db=self.db_path)
            report = rs.index(progress=self._progress)
            for path, why in report.skipped:
                print(f"redstring mcp: skipped {path}: {why}", file=sys.stderr, flush=True)
            with self._lock:
                self.report, self._state = report, None
        except IndexLocked:
            with self._lock:
                self._state = {"state": "other process"}
        except Exception as e:  # noqa: BLE001 - the server must keep answering from the existing index
            traceback.print_exc(file=sys.stderr)
            with self._lock:
                self._state = {"state": "failed", "reason": f"{type(e).__name__}: {str(e)[:300]}"}
        finally:
            if rs:
                rs.close()
            if self.on_done:
                self.on_done()


def open_tools(db=None, folder=None, provider=None, model=None, allow_index: bool = False,
               profile: str = profiles.DEFAULT) -> Tools:
    """The tools as the server runs them: with --folder and no --db, an empty index is created if missing (an older
    one is upgraded, e.g. the schema-3 keyword index) and a background Indexer is attached (not started)."""
    indexer = None
    if folder and not db:  # --folder: keep this folder's index up to date in the background
        w = Redstring(folder)
        if not w.folder.is_dir():
            raise NotADirectoryError(w.folder)
        w.db_path.parent.mkdir(parents=True, exist_ok=True)
        try:  # empty index (tables only) if missing, so the tools can open it before anything is indexed
            with write_lock(w.db_path.with_name(w.db_path.name + ".lock")):
                w.init_store()
        except IndexLocked:  # another process is indexing (and upgrades the index); it exists, or soon will
            pass
        w.close()
        indexer = Indexer(w.folder, w.db_path)
    elif allow_index:
        raise ValueError("--allow-index needs --folder <folder> (and no --db)")
    rs = Redstring(folder, db=db, provider=provider, model=model, read_only=True)
    tools = Tools(rs, indexer, profile)
    if indexer:
        indexer.on_done = tools.request_reload
    return tools
