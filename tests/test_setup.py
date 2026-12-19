"""redstring setup: config discovery, merge with backup, keys, claude-code. Temp HOME / APPDATA; no real config."""
import json
import sys
from pathlib import Path

import pytest

from redstring import setup_client as sc
from redstring.cli import main


@pytest.fixture
def home(tmp_path, monkeypatch):
    h = tmp_path / "home"
    h.mkdir()
    for k, v in (("HOME", h), ("USERPROFILE", h), ("APPDATA", h / "AppData" / "Roaming"),
                 ("LOCALAPPDATA", h / "AppData" / "Local")):
        monkeypatch.setenv(k, str(v))
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: h))
    return h


@pytest.fixture
def notes(tmp_path):
    f = tmp_path / "my notes"
    f.mkdir()
    return f


def desktop_cfg(home) -> Path:
    return sc.candidates("claude-desktop")[0]


EXISTING = {"globalShortcut": "Ctrl+Space", "mcpServers": {"other": {"command": "x", "args": ["1"]}},
            "zLast": {"keep": True}}


@pytest.mark.parametrize("client", ["claude-desktop", "cursor"])
def test_creates_config_when_only_the_client_folder_exists(home, notes, client, capsys):
    cfg = sc.candidates(client)[0]
    cfg.parent.mkdir(parents=True)
    assert main(["setup", client, str(notes)]) == 0
    entry = json.loads(cfg.read_text(encoding="utf-8"))["mcpServers"]["redstring"]
    assert Path(entry["command"]).is_absolute() and Path(entry["command"]).exists()
    assert entry["args"][-3:] == ["mcp", "--folder", str(notes.resolve())] and "env" not in entry
    out = capsys.readouterr().out
    assert "Created" in out and "Undo" in out and not list(cfg.parent.glob("*.bak-*"))


@pytest.mark.parametrize("client", ["claude-desktop", "cursor"])
def test_merge_keeps_other_entries_and_backs_up_byte_for_byte(home, notes, client):
    cfg = sc.candidates(client)[0]
    cfg.parent.mkdir(parents=True)
    old = (json.dumps(EXISTING, indent=4) + "\n").encode()
    cfg.write_bytes(old)
    assert main(["setup", client, str(notes), "--name", "notes", "--allow-index"]) == 0
    new = json.loads(cfg.read_text(encoding="utf-8"))
    assert list(new) == list(EXISTING) and new["globalShortcut"] == "Ctrl+Space" and new["zLast"] == {"keep": True}
    assert list(new["mcpServers"]) == ["other", "notes"] and new["mcpServers"]["other"] == EXISTING["mcpServers"]["other"]
    assert new["mcpServers"]["notes"]["args"][-1] == "--allow-index"
    backups = list(cfg.parent.glob(cfg.name + ".bak-*"))
    assert len(backups) == 1 and backups[0].read_bytes() == old
    assert not cfg.with_name(cfg.name + ".tmp").exists()


def test_same_entry_is_a_no_op_and_a_different_one_needs_force(home, notes, capsys):
    cfg = desktop_cfg(home)
    cfg.parent.mkdir(parents=True)
    assert main(["setup", "claude-desktop", str(notes)]) == 0
    before = cfg.read_bytes()
    assert main(["setup", "claude-desktop", str(notes)]) == 0
    assert cfg.read_bytes() == before and not list(cfg.parent.glob("*.bak-*"))
    assert "nothing changed" in capsys.readouterr().out
    assert main(["setup", "claude-desktop", str(notes), "--allow-index"]) == 1
    assert cfg.read_bytes() == before and "--force" in capsys.readouterr().err
    assert main(["setup", "claude-desktop", str(notes), "--allow-index", "--force"]) == 0
    assert json.loads(cfg.read_text())["mcpServers"]["redstring"]["args"][-1] == "--allow-index"


@pytest.mark.parametrize("bad", ["{not json", "[1, 2]", '{"mcpServers": []}'])
def test_invalid_config_is_never_written(home, notes, bad, capsys):
    cfg = desktop_cfg(home)
    cfg.parent.mkdir(parents=True)
    cfg.write_text(bad, encoding="utf-8")
    assert main(["setup", "claude-desktop", str(notes)]) == 1
    assert cfg.read_text(encoding="utf-8") == bad and len(list(cfg.parent.iterdir())) == 1
    assert "nothing was written" in capsys.readouterr().err


def test_no_or_several_candidates_ask_for_config(home, notes, capsys, monkeypatch):
    assert main(["setup", "claude-desktop", str(notes)]) == 1  # nothing found
    err = capsys.readouterr().err
    assert "No config file or client folder found" in err and "--config" in err and str(desktop_cfg(home)) in err
    two = [home / "a" / "c.json", home / "b" / "c.json"]
    for p in two:
        p.parent.mkdir()
    monkeypatch.setattr(sc, "candidates", lambda client, platform=sys.platform: two)
    assert main(["setup", "claude-desktop", str(notes)]) == 1
    err = capsys.readouterr().err
    assert "Several possible config files" in err and all(str(p) in err for p in two)
    assert not any(p.exists() for p in two)


def test_config_override(home, notes, tmp_path):
    cfg = tmp_path / "custom.json"
    assert main(["setup", "cursor", str(notes), "--config", str(cfg)]) == 0
    assert "redstring" in json.loads(cfg.read_text())["mcpServers"]
    assert main(["setup", "cursor", str(notes), "--config", str(tmp_path / "nope" / "c.json")]) == 1


def test_windows_store_install_is_a_candidate(home):
    pkg = home / "AppData" / "Local" / "Packages" / "Claude_abc123"
    pkg.mkdir(parents=True)
    got = sc.candidates("claude-desktop", platform="win32")
    assert got[1] == pkg / "LocalCache" / "Roaming" / "Claude" / "claude_desktop_config.json"
    # Store app writing to the real %APPDATA%\Claude (seen on a real install): package folder alone is not a match
    (home / "AppData" / "Roaming" / "Claude").mkdir(parents=True)
    assert sc.find_config("claude-desktop", platform="win32") == got[0]
    # Store app virtualised: only the package's LocalCache copy exists
    (home / "AppData" / "Roaming" / "Claude").rmdir()
    got[1].parent.mkdir(parents=True)
    assert sc.find_config("claude-desktop", platform="win32") == got[1]


def test_keys_only_when_passed_masked_and_warned(home, notes, capsys):
    cfg = desktop_cfg(home)
    cfg.parent.mkdir(parents=True)
    assert main(["setup", "claude-desktop", str(notes), "--env", "GROQ_API_KEY=sk-secret-123"]) == 0
    assert json.loads(cfg.read_text())["mcpServers"]["redstring"]["env"] == {"GROQ_API_KEY": "sk-secret-123"}
    out = capsys.readouterr().out
    assert "plain text" in out and "sk-secret-123" not in out and '"GROQ_API_KEY": "***"' in out
    assert main(["setup", "claude-desktop", str(notes), "--name", "x", "--env", "PATH=/evil"]) == 1
    assert main(["setup", "claude-desktop", str(notes), "--name", "bad name!"]) == 1


def test_uvx_entry(home, notes, monkeypatch, tmp_path):
    uvx = tmp_path / "uvx.exe"
    uvx.write_text("")
    monkeypatch.setattr(sc.shutil, "which", lambda name: str(uvx) if name == "uvx" else None)
    e = sc.server_entry(notes, uvx=True)
    assert e["command"] == str(uvx.resolve()) and e["args"][:3] == ["--from", "redstring-kg[mcp]", "redstring"]
    monkeypatch.setattr(sc.shutil, "which", lambda name: None)
    with pytest.raises(sc.SetupError, match="uvx is not on PATH"):
        sc.server_entry(notes, uvx=True)


def test_claude_code_runs_or_prints_the_command(home, notes, monkeypatch, capsys):
    monkeypatch.setattr(sc.shutil, "which", lambda name: None)
    assert main(["setup", "claude-code", str(notes), "--env", "GROQ_API_KEY=sk-secret-9"]) == 0
    out = capsys.readouterr().out
    assert "claude mcp add --scope user --env GROQ_API_KEY=*** --transport stdio redstring --" in out
    assert "sk-secret-9" not in out
    ran = []
    monkeypatch.setattr(sc.shutil, "which", lambda name: "/bin/claude" if name == "claude" else None)
    monkeypatch.setattr(sc.subprocess, "run", lambda argv, **kw: ran.append(argv) or
                        type("R", (), {"returncode": 0, "stdout": "Added", "stderr": ""})())
    assert main(["setup", "claude-code", str(notes)]) == 0
    assert ran[0][:7] == ["/bin/claude", "mcp", "add", "--scope", "user", "--transport", "stdio"]
    assert ran[0][7:9] == ["redstring", "--"] and ran[0][-2:] == ["--folder", str(notes.resolve())]
    assert "claude mcp remove --scope user redstring" in capsys.readouterr().out
    assert main(["setup", "claude-code", str(notes), "--config", "x.json"]) == 1
