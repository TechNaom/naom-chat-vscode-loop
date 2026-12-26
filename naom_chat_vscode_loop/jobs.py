"""Jobs through a private GitHub repo: a cloud agent leaves a job, this computer runs it and sends the result back.

A job names a public repo, and either a guide to check or a task for the Claude on this computer.
Nothing runs until the person here has read it and said yes.
"""

import hashlib
import json
import re
import secrets
import subprocess
import time
from pathlib import Path

from .check import HOME, as_markdown
from .source import GuideError

ALLOWED = {"source", "guide", "section", "ref", "task"}


def _git(*args, cwd=None) -> str:
    try:
        done = subprocess.run(["git", "-c", "core.longpaths=true", *args], cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    except FileNotFoundError:
        raise GuideError("Git is needed for jobs. Get it from https://git-scm.com") from None
    if done.returncode:
        raise GuideError(f"git {args[0]} did not work: {done.stderr.strip()[-300:]}")
    return done.stdout


def sync(repo: str):
    """Get the newest jobs. Uses the Git sign-in this computer already has."""
    if Path(repo).is_dir():  # a repo in a folder, for example on a shared drive
        address = repo
    elif re.fullmatch(r"[\w.-]+/[\w.-]+", repo):
        address = f"https://github.com/{repo}.git"
    else:
        raise GuideError("Write the jobs repo as OWNER/REPO")
    # A short name, because Windows does not like long paths
    short = re.sub(r"[^\w-]+", "-", Path(repo).name)[:30]
    folder = HOME / "jobs" / f"{short}-{hashlib.sha256(repo.encode()).hexdigest()[:8]}"
    if (folder / ".git").exists():
        if _git("ls-remote", "--heads", "origin", cwd=folder).strip():  # a new repo has nothing to pull yet
            branch = _git("branch", "--show-current", cwd=folder).strip()
            _git("pull", "--rebase", "--quiet", "origin", branch, cwd=folder)
    else:
        folder.parent.mkdir(parents=True, exist_ok=True)
        _git("clone", "--quiet", address, str(folder))
    return folder


def waiting(folder) -> list:
    """Jobs without a result yet, as (name, job) or (name, GuideError)."""
    found = []
    for path in sorted((folder / "jobs").glob("*.json")):
        if (folder / "results" / path.name).exists():
            continue
        try:
            job = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(job, dict) or not all(isinstance(v, str) for v in job.values()):
                raise ValueError
            extra = set(job) - ALLOWED
            if extra:
                raise GuideError(f"Unknown entries in the job: {', '.join(sorted(extra))}")
            if not re.fullmatch(r"(https://github\.com/)?[\w.-]+/[\w.-]+", job.get("source", "")):
                raise GuideError("A job must name a GitHub repo as its source")
            if "task" in job and set(job) & {"guide", "section"}:
                raise GuideError("A job is either a task or a guide check, not both")
            found.append((path.stem, job))
        except ValueError:
            found.append((path.stem, GuideError("The job file is not valid")))
        except GuideError as error:
            found.append((path.stem, error))
    return found


def send_job(repo: str, job: dict) -> str:
    """Leave a job for the other computer. Returns its name."""
    folder = sync(repo)
    name = time.strftime("%Y%m%d-%H%M%S-") + secrets.token_hex(2)
    (folder / "jobs").mkdir(exist_ok=True)
    path = folder / "jobs" / f"{name}.json"
    path.write_text(json.dumps(job, indent=2, ensure_ascii=False), encoding="utf-8")
    problem = next((j for n, j in waiting(folder) if n == name and isinstance(j, GuideError)), None)
    if problem:
        path.unlink()
        raise problem
    _save(folder, "jobs", f"New job {name}")
    return name


def read_result(repo: str, name: str) -> str:
    if not re.fullmatch(r"[\w-]+", name):
        raise GuideError(f"Not a job name: {name}")
    folder = sync(repo)
    path = folder / "results" / f"{name}.md"
    if path.exists():
        return path.read_text(encoding="utf-8")
    if (folder / "jobs" / f"{name}.json").exists():
        return "No result yet. On the other computer, run: naom-chat-vscode-loop jobs " + repo
    raise GuideError(f"No job called {name}")


def report_text(report: dict) -> str:
    """The result of a task, or of a job that did not run."""
    out = [f"# {report['summary']}", ""]
    if report.get("answer"):
        out += [report["answer"], ""]
    if report.get("changes"):
        out += ["## Changes", "", "````diff", report["changes"], "````", ""]
    return "\n".join(out)


def _save(folder, what: str, message: str):
    """Commit and push, also when the other side has added something meanwhile."""
    _git("add", what, cwd=folder)
    _git("commit", "--quiet", "-m", message, cwd=folder)
    try:
        _git("push", "--quiet", "origin", "HEAD", cwd=folder)
    except GuideError:
        branch = _git("branch", "--show-current", cwd=folder).strip()
        _git("pull", "--rebase", "--quiet", "origin", branch, cwd=folder)
        _git("push", "--quiet", "origin", "HEAD", cwd=folder)


def send_result(folder, name: str, report: dict):
    results = folder / "results"
    results.mkdir(exist_ok=True)
    (results / f"{name}.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    text = as_markdown(report) if "steps" in report else report_text(report)
    (results / f"{name}.md").write_text(text, encoding="utf-8")
    _save(folder, "results", f"Result for {name}: {report['summary']}")
