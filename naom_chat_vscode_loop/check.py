"""One check from start to end. The command, the MCP server and the job queue all use this."""

import hashlib
import json
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path

from . import __version__
from .guide import read_steps, this_system
from .runner import as_dict, run_steps, summary
from .source import GuideError, copy_project, find_guide

HOME = Path.home() / ".naom-chat-vscode-loop"
MARK = {"passed": "✅", "failed": "❌", "needs you": "✋", "still running": "⏳", "skipped": "➖", "not reached": "➖"}


@contextmanager
def prepared(source: str, guide: str = "", section: str = "", ref: str = ""):
    """Give a clean copy of the project and the steps found in its guide."""
    with tempfile.TemporaryDirectory(prefix="ncvl-", ignore_cleanup_errors=True) as folder:
        project = copy_project(source, Path(folder).resolve(), ref)
        path = find_guide(project, guide)
        steps = read_steps(path.read_text(encoding="utf-8", errors="replace"), section=section)
        if not steps:
            raise GuideError("No commands found. Mark command blocks as ```bash or ```powershell, or check --section.")
        yield project, path.relative_to(project).as_posix(), steps


def fingerprint(project: Path) -> str:
    """Changes when any file in the project changes, so a yes counts only for what was shown."""
    total = hashlib.sha256()
    for path in sorted(p for p in project.rglob("*") if p.is_file()):
        total.update(path.relative_to(project).as_posix().encode() + b"\0" + path.read_bytes() + b"\0")
    return total.hexdigest()[:12]


def question(source: str, guide: str, steps: list, project: Path) -> str:
    """What the person sees before anything runs."""
    lines = [f"Run these commands from {source} ({guide}) on this computer?", ""]
    for step in steps:
        if not step.skip:
            lines.append(f"{step.number}. {step.command}")
    lines += ["", "They run in a temporary copy of the project, but they are real commands:",
              "they can use the internet and change this computer. Say yes only if you trust them.",
              f"Project fingerprint: {fingerprint(project)}"]
    return "\n".join(lines)


def make_report(source: str, guide: str, results: list) -> dict:
    report = {
        "source": source, "guide": guide, "system": this_system(), "version": __version__,
        "time": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "summary": summary(results),
        "ok": not any(r.status in ("failed", "still running", "needs you") for r in results)
        and any(r.status == "passed" for r in results),
        "steps": as_dict(results),
    }
    HOME.mkdir(parents=True, exist_ok=True)
    line = json.dumps(report, ensure_ascii=False)
    with (HOME / "log.jsonl").open("a", encoding="utf-8") as log:
        log.write(line + "\n")
    return report


def execute(source: str, guide: str, steps: list, project: Path, timeout: int = 300, on_step=None) -> dict:
    return make_report(source, guide, run_steps(steps, project, timeout, on_step=on_step))


def as_markdown(report: dict) -> str:
    out = [f"# {report['summary']}", "",
           f"{report['source']}, `{report['guide']}`, tested on {report['system']} at {report['time']}", "",
           "| Step | Line | Command | Result |", "| --- | --- | --- | --- |"]
    for s in report["steps"]:
        command = s["command"].replace("\n", " ").replace("|", "\\|")
        note = f" ({s['reason']})" if s["reason"] else ""
        out.append(f"| {s['number']} | {s['line']} | `{command}` | {MARK[s['status']]} {s['status']}{note} |")
    for s in report["steps"]:
        if s["status"] in ("failed", "still running", "needs you"):
            fence = "````"
            out += ["", f"## Step {s['number']}: {s['status']}", "", fence, s["output"] or "(no output)", fence]
    return "\n".join(out) + "\n"
