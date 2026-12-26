"""Give a task to the Claude Code on this computer, in a temporary copy of the project."""

import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from .runner import _stop, clean_environment, hide_secrets
from .source import GuideError, copy_project

LIMIT = 60000  # characters of changes sent back


def task_question(job: dict, allow_commands: bool) -> str:
    """What the person sees before Claude starts."""
    may = ("read and edit the copy, and RUN COMMANDS on this computer" if allow_commands
           else "read and edit the copy, but not run commands")
    return "\n".join([
        f"Let Claude Code on this computer do this task in a copy of {job['source']}?", "",
        job["task"], "",
        f"Claude may {may}. It uses your own Claude plan.",
        "Say yes only if you know who sent this and the task looks right.",
    ])


def _git(project: Path, *args) -> str:
    done = subprocess.run(["git", "-c", "user.name=naom-chat-vscode-loop", "-c", "user.email=naom-chat-vscode-loop@localhost",
                           "-c", "core.autocrlf=false", "-c", "core.longpaths=true", *args],
                          cwd=project, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if done.returncode:
        raise GuideError(f"git {args[0]} did not work: {done.stderr.strip()[-300:]}")
    return done.stdout


def run_task(job: dict, allow_commands: bool, timeout: int) -> dict:
    claude = shutil.which("claude")
    if not claude:
        raise GuideError("Claude Code is not installed on this computer. See https://code.claude.com")
    if not shutil.which("git"):
        raise GuideError("Git is needed for tasks. Get it from https://git-scm.com")
    command = [claude, "-p", "--permission-mode", "acceptEdits"]
    if allow_commands:
        command += ["--allowedTools", "Bash,PowerShell"]
    with tempfile.TemporaryDirectory(prefix="ncvl-", ignore_cleanup_errors=True) as folder:
        project = copy_project(job["source"], Path(folder).resolve(), job.get("ref", ""))
        _git(project, "init", "--quiet")
        _git(project, "add", "--all")
        _git(project, "commit", "--quiet", "--allow-empty", "-m", "before")
        # The task goes in as input, not as an argument, so quotes and new lines are safe on every system
        process = subprocess.Popen(command, cwd=project, env=clean_environment(), stdin=subprocess.PIPE,
                                   stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True)
        try:
            answer, _ = process.communicate(job["task"].encode("utf-8"), timeout=timeout)
            summary = "Claude finished the task" if process.returncode == 0 else "Claude stopped with an error"
        except subprocess.TimeoutExpired:
            _stop(process)
            answer, _ = process.communicate()
            summary = f"Stopped after {timeout} seconds"
        except KeyboardInterrupt:
            _stop(process)
            raise
        _git(project, "add", "--all")
        changes = hide_secrets(_git(project, "diff", "--cached", "HEAD"))
    if len(changes) > LIMIT:
        changes = changes[:LIMIT] + "\n... cut here, the changes are longer"
    return {"ok": process.returncode == 0, "source": job["source"], "task": job["task"], "summary": summary,
            "answer": hide_secrets(re.sub(r"\r+\n", "\n", answer.decode("utf-8", "replace"))).strip(), "changes": changes}
