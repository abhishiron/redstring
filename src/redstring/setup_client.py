"""redstring setup <client> <folder>: add a Redstring MCP server to Claude Desktop's or Cursor's config file (backup,
atomic write, other entries untouched), or to Claude Code through `claude mcp add`. No network, no indexing (the
server indexes the folder itself on first start)."""
import json
import os
import re
import shutil
import subprocess
import sys
import sysconfig
from datetime import datetime
from pathlib import Path

CLIENTS = ("claude-desktop", "cursor", "claude-code")
KEY_VARS = ("GROQ_API_KEY", "WANDB_API_KEY", "WANDB_PROJECT", "OPENROUTER_API_KEY", "REDSTRING_BASE_URL",
            "REDSTRING_API_KEY", "REDSTRING_MODEL", "REDSTRING_PROVIDER")
_NAME = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


class SetupError(Exception):
    """Nothing was written; the message says why and what to do."""


def candidates(client: str, platform: str = sys.platform) -> list[Path]:
    """Config paths the client may use on this platform (whether or not they exist)."""
    home = Path.home()
    if client == "cursor":
        return [home / ".cursor" / "mcp.json"]
    if platform == "darwin":
        return [home / "Library" / "Application Support" / "Claude" / "claude_desktop_config.json"]
    if platform == "win32":
        out = [Path(os.environ.get("APPDATA", home / "AppData" / "Roaming")) / "Claude" / "claude_desktop_config.json"]
        local = Path(os.environ.get("LOCALAPPDATA", home / "AppData" / "Local")) / "Packages"
        # Windows Store (MSIX) install: config under the package's virtualised AppData
        out += sorted(p / "LocalCache" / "Roaming" / "Claude" / "claude_desktop_config.json"
                      for p in (local.glob("Claude_*") if local.is_dir() else []))
        return out
    return [home / ".config" / "Claude" / "claude_desktop_config.json"]


def find_config(client: str, override: str | None = None, platform: str = sys.platform) -> Path:
    """The config file to edit: --config if given, else the one candidate whose file or client folder exists."""
    if override:
        p = Path(override).expanduser().resolve()
        if not p.parent.is_dir():
            raise SetupError(f"--config {p}: folder {p.parent} does not exist")
        return p
    checked = candidates(client, platform)
    found = [p for p in checked if p.exists() or p.parent.is_dir()]
    if len(found) == 1:
        return found[0]
    what = "No config file or client folder found" if not found else "Several possible config files found"
    raise SetupError(f"{what} for {client}. Checked:\n" + "\n".join(f"  {p}" + ("  (found)" if p in found else "")
                                                                       for p in checked)
                     + "\nPass the file to edit with --config PATH.")


def server_entry(folder: Path, allow_index: bool = False, env: dict | None = None, uvx: bool = False) -> dict:
    """The mcpServers entry: absolute command, `mcp --folder <abs folder>`."""
    args = ["mcp", "--folder", str(folder)] + (["--allow-index"] if allow_index else [])
    if uvx:
        exe = shutil.which("uvx")
        if not exe:
            raise SetupError("--uvx: uvx is not on PATH")
        command, args = str(Path(exe).resolve()), ["--from", "redstring-kg[mcp]", "redstring", *args]
    else:
        script = Path(sysconfig.get_path("scripts")) / ("redstring.exe" if os.name == "nt" else "redstring")
        command, args = (str(script), args) if script.is_file() else (sys.executable, ["-m", "redstring.cli", *args])
    entry = {"command": command, "args": args}
    if env:
        entry["env"] = dict(env)
    return entry


def merge(path: Path, name: str, entry: dict, force: bool = False) -> tuple[str, Path | None]:
    """Set mcpServers[name] = entry in the JSON file at path; every other key and entry kept, in order. Returns
    ("created" | "unchanged" | "updated", backup path or None). The old file is copied byte for byte first, then
    replaced atomically."""
    data, raw = {}, None
    if path.exists():
        raw = path.read_bytes()
        try:
            data = json.loads(raw.decode("utf-8-sig") or "{}")
        except (UnicodeDecodeError, ValueError) as e:
            raise SetupError(f"{path} is not valid JSON ({e}); nothing was written. Fix it or pass another --config.")
        if not isinstance(data, dict) or not isinstance(data.get("mcpServers", {}), dict):
            raise SetupError(f"{path}: expected a JSON object with an object \"mcpServers\"; nothing was written.")
    servers = data.setdefault("mcpServers", {})
    if name in servers:
        if servers[name] == entry:
            return "unchanged", None
        if not force:
            raise SetupError(f"{path} already has a different \"{name}\" server. Use --name for a second one, or "
                             "--force to replace it.")
    servers[name] = entry
    backup = None
    if raw is not None:
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        backup, i = path.with_name(f"{path.name}.bak-{stamp}"), 2
        while backup.exists():
            backup, i = path.with_name(f"{path.name}.bak-{stamp}-{i}"), i + 1
        backup.write_bytes(raw)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, path)
    return ("updated" if raw is not None else "created"), backup


def _masked(entry: dict) -> dict:
    return {**entry, "env": {k: "***" for k in entry["env"]}} if entry.get("env") else entry


def parse_env(pairs: list[str] | None) -> dict:
    env = {}
    for kv in pairs or []:
        k, sep, v = kv.partition("=")
        if not sep or not v:
            raise SetupError(f"--env wants KEY=VALUE, got {k!r}")
        if k not in KEY_VARS:
            raise SetupError(f"--env {k}: not a Redstring provider variable ({', '.join(KEY_VARS)})")
        env[k] = v
    return env


def setup(client: str, folder: str, name: str = "redstring", allow_index: bool = False, env_pairs=None,
          force: bool = False, uvx: bool = False, config: str | None = None, out=print) -> int:
    if client not in CLIENTS:
        raise SetupError(f"client must be one of {', '.join(CLIENTS)}")
    if not _NAME.match(name):
        raise SetupError("--name: 1-64 letters, digits, '-' or '_'")
    root = Path(folder).expanduser().resolve()
    if not root.is_dir():
        raise SetupError(f"{root} is not a folder")
    env = parse_env(env_pairs)
    entry = server_entry(root, allow_index, env, uvx)
    if client == "claude-code":
        if config:
            raise SetupError("--config does not apply to claude-code (Claude Code keeps its own config)")
        return _claude_code(name, entry, out)
    path = find_config(client, config)
    status, backup = merge(path, name, entry, force)
    for k in env:
        out(f"Warning: {k} is stored in plain text in {path}. Anyone who can read that file can use the key.")
    if status == "unchanged":
        out(f"{path} already has this \"{name}\" server; nothing changed.")
        return 0
    out(f"{'Created' if status == 'created' else 'Updated'} {path}: mcpServers.{name} =\n"
        + json.dumps(_masked(entry), indent=2))
    copy = "copy" if os.name == "nt" else "cp"
    out("Undo: " + (f'restore the backup with: {copy} "{backup}" "{path}"' if backup else f"delete {path}")
        + f'  (or remove the "{name}" entry)')
    out("Quit Claude Desktop completely and start it again." if client == "claude-desktop"
        else "Restart Cursor (or reload its MCP servers in Settings).")
    out(f"On first start the server indexes {root} in the background (local, free).")
    return 0


def _claude_code(name: str, entry: dict, out) -> int:
    env_args = [a for k, v in entry.get("env", {}).items() for a in ("--env", f"{k}={v}")]
    argv = ["mcp", "add", "--scope", "user", *env_args, "--transport", "stdio", name, "--", entry["command"],
            *entry["args"]]
    shown = " ".join(_quote(a.split("=", 1)[0] + "=***" if i and argv[i - 1] == "--env" else a)
                     for i, a in enumerate(argv))
    shown = "claude " + shown
    for k in entry.get("env", {}):
        out(f"Warning: {k} will be stored in plain text in Claude Code's config. Anyone who can read it can use the "
            "key.")
    claude = shutil.which("claude")
    if not claude:
        out("claude is not on PATH. Run this yourself (replace *** with your key, if any):\n  " + shown)
        return 0
    r = subprocess.run([claude, *argv], capture_output=True, text=True)
    out(f"Ran: {shown}\n{(r.stdout + r.stderr).strip()}")
    if r.returncode == 0:
        out(f"Undo: claude mcp remove --scope user {name}")
        out("On first start the server indexes the folder in the background (local, free).")
    return r.returncode


def _quote(a: str) -> str:
    return f'"{a}"' if any(c in a for c in " \t'\"") else a
