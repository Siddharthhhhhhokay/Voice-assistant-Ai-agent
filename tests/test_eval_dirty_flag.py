"""The agent eval must record a dirty backend/evals tree, so a results file never claims clean code it did not run."""
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "evals"))
import run_agent_eval  # noqa: E402


def test_git_sha_checks_backend_and_evals_from_the_repo_top(monkeypatch):
    calls = []

    def fake(cmd, cwd=None, text=None):
        calls.append(cmd)
        return "abc123\n" if cmd[:2] == ["git", "rev-parse"] else " M backend/llm/merge.py\n"

    monkeypatch.setattr(subprocess, "check_output", fake)
    sha, dirty = run_agent_eval.git_sha()
    assert sha == "abc123" and dirty is True
    status = [c for c in calls if c[:2] == ["git", "status"]][0]
    assert ":(top)backend" in status and ":(top)evals" in status
