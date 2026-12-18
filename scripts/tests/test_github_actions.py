"""Tests for the GitHub Actions move: runner paths, Drive fetch choice, the gate, and the workflow.

Run from the vault's scripts/ folder:  python -m pytest -q tests/test_github_actions.py
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

SCRIPTS = Path(__file__).resolve().parents[1]
VAULT = SCRIPTS.parent
sys.path.insert(0, str(SCRIPTS))

import ci_gate  # noqa: E402
import fetch_new_sources  # noqa: E402

WORKFLOW = VAULT / ".github" / "workflows" / "wiki.yml"


def _runner_values(tmp_path: Path, extra_env: dict[str, str]) -> dict:
    """Import wiki_runner in a fresh process with the given environment and report its path settings."""
    code = (
        "import json, wiki_runner as w;"
        "print(json.dumps({'py': w.VENV_PYTHON, 'router': w.FREE_ROUTER, 'tools': w.ALLOWED_TOOLS}))"
    )
    env = {**os.environ, "HOME": str(tmp_path / "home"), **extra_env}
    (tmp_path / "home").mkdir(exist_ok=True)
    res = subprocess.run([sys.executable, "-c", code], cwd=SCRIPTS, env=env, text=True, capture_output=True)
    assert res.returncode == 0, res.stderr
    return json.loads(res.stdout.strip().splitlines()[-1])


# ---------------------------------------------------------------- runner

def test_runner_uses_repo_git_dir_and_env_python(tmp_path: Path) -> None:
    root = tmp_path / "vault"
    root.mkdir()
    vals = _runner_values(
        tmp_path,
        {
            "WIKI_ROOT": str(root),
            "WIKI_GIT_DIR": str(root / ".git"),
            "WIKI_STATE_DIR": str(root / ".wiki-state"),
            "WIKI_PYTHON": "/opt/py/bin/python",
        },
    )
    assert vals["py"] == "/opt/py/bin/python"
    git_tool = [t for t in vals["tools"] if t.startswith("Bash(git ")][0]
    assert f"--git-dir={root.resolve() / '.git'}" in git_tool
    assert ".wiki-git" not in git_tool
    assert f"Bash(/opt/py/bin/python {root.resolve()}/scripts/*)" in vals["tools"]


def test_runner_falls_back_to_current_python_without_venv(tmp_path: Path) -> None:
    env = {k: "" for k in ("WIKI_PYTHON",)}
    vals = _runner_values(tmp_path, env)
    assert vals["py"] == sys.executable


def test_runner_prefers_mac_venv_when_present(tmp_path: Path) -> None:
    venv_py = tmp_path / "home" / ".wiki-venv" / "bin" / "python"
    venv_py.parent.mkdir(parents=True)
    venv_py.write_text("")
    vals = _runner_values(tmp_path, {"WIKI_PYTHON": ""})
    assert vals["py"] == str(venv_py)


def test_free_router_missing_is_a_clean_failure(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import wiki_runner

    monkeypatch.setattr(wiki_runner, "VENV_PYTHON", str(tmp_path / "no-such-python"))
    ok, msg = wiki_runner.invoke_free_router("hi", timeout=5)
    assert ok is False and "could not start" in msg

    monkeypatch.setattr(wiki_runner, "VENV_PYTHON", sys.executable)
    monkeypatch.setattr(wiki_runner, "FREE_ROUTER", str(tmp_path / "missing_router.py"))
    ok, msg = wiki_runner.invoke_free_router("hi", timeout=30)
    assert ok is False and msg


def test_limit_message_still_reads_as_quota_when_router_absent() -> None:
    import wiki_runner

    err = "Both Claude and free-router failed. Claude=(rc=1: You've hit your limit) Router=(free-router could not start)"
    assert wiki_runner.is_quota_exhausted(err)


# ---------------------------------------------------------------- Drive fetch choice

def test_pick_new_skips_existing_and_oversized(tmp_path: Path) -> None:
    root = tmp_path
    (root / "raw").mkdir()
    (root / "raw" / "have.md").write_text("x")
    entries = [
        {"Path": "books/old.pdf", "Size": 10},
        {"Path": "scan.DJVU", "Size": 10},
        {"Path": "have.md", "Size": 1},
        {"Path": "notes/new.md", "Size": 10},
        {"Path": "notes/extra.txt", "Size": 1},
        {"Path": "huge.md", "Size": 60 * 1024 * 1024},
        {"Path": "assets/old/img.png", "Size": 1},
        {"Path": "factcheck/x.md", "Size": 1},
        {"Path": ".hidden/x.md", "Size": 1},
        {"Path": "photo.jpg", "Size": 1},
    ]
    wanted, warnings = fetch_new_sources.pick_new(entries, root)
    assert wanted == ["notes/extra.txt", "notes/new.md"]
    assert warnings and "huge.md" in warnings[0]


def test_fetch_without_remote_is_a_no_op(capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("WIKI_DRIVE_RAW", raising=False)
    assert fetch_new_sources.main(["--remote", "", "--check"]) == 0
    assert "new_sources=0" in capsys.readouterr().out


# ---------------------------------------------------------------- gate

def _gate(root: Path, *extra: str) -> dict[str, str]:
    import io
    from contextlib import redirect_stdout

    buf = io.StringIO()
    with redirect_stdout(buf):
        ci_gate.main(["--wiki-root", str(root), "--state-dir", str(root / ".wiki-state"), *extra])
    return dict(line.split("=", 1) for line in buf.getvalue().splitlines())


def test_gate_idle_pending_changed_and_new(tmp_path: Path) -> None:
    root = tmp_path
    state = root / ".wiki-state"
    state.mkdir()
    raw = root / "raw"
    (raw / "assets").mkdir(parents=True)
    (raw / "assets" / "ignored.md").write_text("ignored")
    (raw / "empty.md").write_text("   ")
    src = raw / "a.md"
    src.write_text("hello")
    (state / "ingested.json").write_text(json.dumps({"raw/a.md": ci_gate._sha256(src)}))
    assert _gate(root)["has_work"] == "false"

    assert _gate(root, "--new-sources", "2")["has_work"] == "true"

    src.write_text("hello, changed")
    out = _gate(root)
    assert out["has_work"] == "true" and "raw text" in out["reason"]


# ---------------------------------------------------------------- workflow file

def _workflow() -> dict:
    data = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    data["on"] = data.pop(True, data.get("on"))  # PyYAML reads the bare key `on` as True
    return data


def test_workflow_shape() -> None:
    wf = _workflow()
    assert wf["concurrency"] == {"group": "wiki-runner", "cancel-in-progress": False}
    assert wf["permissions"] == {"contents": "write"}
    job = wf["jobs"]["run"]
    steps = {s.get("name"): s for s in job["steps"]}
    assert steps["Check out the wiki"]["with"]["persist-credentials"] is False
    assert wf["env"]["WIKI_GIT_DIR"].endswith("/.git")
    runner_env = steps["Run the wiki runner"]["env"]
    assert "CLAUDE_CODE_OAUTH_TOKEN" in runner_env
    # An API key would outrank the Pro token and bill the API; --bare ignores the token.
    all_env = [wf.get("env", {}), job.get("env", {})] + [s.get("env", {}) for s in job["steps"]]
    assert not any("ANTHROPIC_API_KEY" in e or "ANTHROPIC_AUTH_TOKEN" in e for e in all_env)
    assert all("--bare" not in (s.get("run") or "") for s in job["steps"])
    # Every schedule line must be handled by the Pick step.
    pick = steps["Pick the action"]["run"]
    # Read the cron strings from the text, so this also passes while the schedule is commented out.
    import re

    crons = re.findall(r'cron:\s*"([^"]+)"', WORKFLOW.read_text(encoding="utf-8"))
    assert len(crons) == 3
    for cron in crons:
        if cron != "17 */4 * * *":
            assert f'"{cron}"' in pick
    options = wf["on"]["workflow_dispatch"]["inputs"]["action"]["options"]
    assert set(options) == {"ingest", "lint", "newsletter", "connect", "answer", "ask"}


def test_workflow_shell_steps_parse_in_bash() -> None:
    wf = _workflow()
    for step in wf["jobs"]["run"]["steps"]:
        script = step.get("run")
        if not script:
            continue
        res = subprocess.run(["bash", "-n"], input=script, text=True, capture_output=True)
        assert res.returncode == 0, f"{step['name']}: {res.stderr}"
