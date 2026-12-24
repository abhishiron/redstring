"""0.5.1 first-run fixes: provider error text, index found in a subfolder, ~ in paths, --k range, closed pipe."""
import errno
import os
import subprocess
import sys
import textwrap

import pytest
from pydantic import TypeAdapter, ValidationError

from redstring import api, cli, llm, tools
from redstring.api import Redstring, find_db, indexes_below, not_found


# -- "No LLM provider configured": a one-line example for the user's shell first --------------------------------------
@pytest.mark.parametrize("windows, example", [(True, '$env:GROQ_API_KEY = "your-key"'),
                                              (False, "export GROQ_API_KEY=your-key")])
def test_no_provider_message_starts_with_an_example_for_the_shell(windows, example):
    lines = llm.no_provider(windows).splitlines()
    assert lines[0] == "No LLM provider configured. For example:" and lines[1].strip().startswith(example)
    other = "export GROQ" if windows else "$env:"
    rest = "\n".join(lines[2:])
    assert other not in llm.no_provider(windows)
    assert "until the terminal window is closed" in rest and "WANDB_API_KEY" in rest and "REDSTRING_BASE_URL" in rest
    assert "`redstring search` needs no key" in rest


def test_resolve_uses_this_systems_example(monkeypatch):
    for k in ("WANDB_API_KEY", "GROQ_API_KEY", "OPENROUTER_API_KEY", "REDSTRING_BASE_URL", "REDSTRING_PROVIDER"):
        monkeypatch.delenv(k, raising=False)
    with pytest.raises(RuntimeError) as e:
        llm.resolve()
    assert str(e.value) == llm.no_provider(os.name == "nt")


# -- "No Redstring index here": point at an index in a subfolder -------------------------------------------------------
def make_index(folder):
    (folder / ".redstring").mkdir(parents=True)
    (folder / ".redstring" / "redstring.db").write_bytes(b"")


def test_one_index_below_is_named_with_the_cd_command(tmp_path):
    make_index(tmp_path / "examples" / "notes")
    assert not_found(tmp_path).endswith('Found one in examples/notes. Run: cd "examples/notes"')


def test_several_indexes_list_three_and_count_the_rest(tmp_path):
    for name in ("a", "b", "c", "d"):
        make_index(tmp_path / name)
    msg = not_found(tmp_path)
    assert "Found 4 in subfolders: a, b, c and 1 more." in msg and "Run: cd" in msg


def test_no_index_anywhere_keeps_the_index_hint(tmp_path):
    (tmp_path / "empty").mkdir()
    assert not_found(tmp_path) == "No Redstring index here or in a parent folder. Run: redstring index <folder>"


def test_skipped_folders_and_depth(tmp_path):
    make_index(tmp_path / ".git" / "x")                       # hidden
    make_index(tmp_path / "node_modules" / "pkg")              # node_modules
    (tmp_path / "venv").mkdir()
    (tmp_path / "venv" / "pyvenv.cfg").write_text("home = x\n")
    make_index(tmp_path / "venv" / "lib")                      # virtual environment
    make_index(tmp_path / "conda" / "sub")
    (tmp_path / "conda" / "conda-meta").mkdir()                # conda environment
    make_index(tmp_path / "l1" / "l2" / "l3")                  # 3 levels: found
    make_index(tmp_path / "m1" / "m2" / "m3" / "m4")           # 4 levels: too deep
    assert indexes_below(tmp_path) == [tmp_path / "l1" / "l2" / "l3"]


def test_links_are_not_followed(tmp_path):
    target = tmp_path / "elsewhere"
    make_index(target / "notes")
    root = tmp_path / "root"
    root.mkdir()
    link = root / "link"
    if os.name == "nt":  # a junction needs no admin rights; Python 3.11 does not call it a symlink
        subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(target)], check=True, capture_output=True)
    else:
        os.symlink(target, link, target_is_directory=True)
    assert (link / "notes" / ".redstring" / "redstring.db").exists() and indexes_below(root) == []


def test_the_look_stops_after_its_budget(tmp_path):
    for i in range(30):
        (tmp_path / f"d{i:02d}").mkdir()
    make_index(tmp_path / "zz")  # sorted last
    assert indexes_below(tmp_path, budget=10) == []
    assert indexes_below(tmp_path) == [tmp_path / "zz"]


def test_cli_prints_the_hint(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("REDSTRING_DB", raising=False)
    make_index(tmp_path / "examples" / "notes")
    monkeypatch.chdir(tmp_path)
    assert cli.main(["search", "anything"]) == 1
    assert 'Found one in examples/notes. Run: cd "examples/notes"' in capsys.readouterr().err


# -- ~ in folder and --db paths (Windows PowerShell passes it through as typed) ----------------------------------------
@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    return tmp_path


def test_tilde_is_expanded_in_folder_db_and_env(home, monkeypatch, capsys):
    rs = Redstring("~/notes")
    assert rs.folder == home / "notes" and rs.db_path == home / "notes" / ".redstring" / "redstring.db"
    assert Redstring(db="~/x/redstring.db").db_path == home / "x" / "redstring.db"
    monkeypatch.setenv("REDSTRING_DB", "~/y.db")
    assert find_db() == home / "y.db"
    assert cli.main(["index", "~/missing"]) == 1
    assert f"Folder not found: {home / 'missing'}" in capsys.readouterr().err


# -- --k: a usage error with the range, and --help states it ------------------------------------------------------------
def test_k_range_matches_the_mcp_tool():
    TypeAdapter(tools.K).validate_python(cli.MAX_K)
    with pytest.raises(ValidationError):
        TypeAdapter(tools.K).validate_python(cli.MAX_K + 1)


@pytest.mark.parametrize("k", ["0", "51", "400"])
def test_k_out_of_range_is_a_usage_error(k, capsys):
    with pytest.raises(SystemExit) as e:
        cli.main(["search", "x", "--k", k])
    err = capsys.readouterr().err
    assert e.value.code == 2 and err.startswith("usage:") and f"argument --k: {k} is out of range: use 1 to 50" in err
    assert "validation error" not in err


def test_search_help_states_the_limit(capsys):
    with pytest.raises(SystemExit):
        cli.main(["search", "--help"])
    assert "passages to show, 1-50 (default 10)" in " ".join(capsys.readouterr().out.split())


# -- a closed pipe (redstring search | head) ends quietly ------------------------------------------------------------
def test_closed_pipe_exits_without_a_traceback():
    flood = textwrap.dedent("""
        import sys
        from redstring import cli
        def flood(a):
            for i in range(300000):
                print("passage", i, "x" * 60)
            return 0
        cli.cmd_search = flood
        sys.exit(cli.main(["search", "x"]))
    """)
    p = subprocess.Popen([sys.executable, "-c", flood], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                         cwd=os.path.dirname(os.path.dirname(api.__file__)))
    p.stdout.read(100)
    p.stdout.close()  # like head after its first lines
    err = p.stderr.read().decode("utf-8", "replace")
    assert p.wait(timeout=60) == 1
    assert "Traceback" not in err and "Exception ignored" not in err and "BrokenPipeError" not in err


def test_other_einval_errors_are_not_hidden(monkeypatch):
    def bad(a):
        raise OSError(errno.EINVAL, "Invalid argument", "C:\\bad:name")
    monkeypatch.setattr(cli, "cmd_search", bad)
    with pytest.raises(OSError):
        cli.main(["search", "x"])
