"""The naom-chat-vscode-loop command."""

import argparse
import json
import sys
import time

from . import __version__
from .check import MARK, as_markdown, execute, prepared, question
from .source import GuideError


def _ask(text: str) -> bool:
    print(text)
    try:
        return input("\nType yes to run, or press Enter to stop: ").strip().lower() in ("y", "yes")
    except EOFError:
        return False


def _show(result):
    note = f"  ({result.reason})" if result.reason else f"  {result.seconds}s"
    print(f"{MARK[result.status]} {result.number}. {result.command.splitlines()[0]}{note}", flush=True)
    if result.status in ("failed", "still running", "needs you") and result.output:
        print("   " + "\n   ".join(result.output.splitlines()[-15:]))


def _list(a) -> int:
    with prepared(a.source, a.guide, a.section, a.ref) as (_, guide, steps):
        print(f"{guide}: {len(steps)} commands")
        for s in steps:
            print(f"  {s.number}. (line {s.line}) {s.command}" + (f"  [skipped: {s.skip}]" if s.skip else ""))
    return 0


def _run(a) -> int:
    with prepared(a.source, a.guide, a.section, a.ref) as (project, guide, steps):
        if not any(not s.skip for s in steps):
            raise GuideError("Nothing to run on this system. See the list with: naom-chat-vscode-loop list")
        if not a.yes and not _ask(question(a.source, guide, steps, project)):
            print("Nothing was run.")
            return 2
        report = execute(a.source, guide, steps, project, a.timeout, _show)
    print("\n" + report["summary"])
    if a.output:
        text = json.dumps(report, indent=2, ensure_ascii=False) if a.output.endswith(".json") else as_markdown(report)
        with open(a.output, "w", encoding="utf-8") as out:
            out.write(text)
        print(f"Report saved: {a.output}")
    return 0 if report["ok"] else 1


def _do_job(a, name: str, job) -> dict:
    """Show the job, ask, do it, and give back the report."""
    from .task import run_task, task_question

    try:
        if isinstance(job, GuideError):
            raise job
        source = job["source"]
        if "task" in job:
            if not _ask(task_question(job, a.allow_commands)):
                return {"ok": False, "source": source, "summary": "The person said no, so nothing was run"}
            print("Claude is working on it...", flush=True)
            return run_task(job, a.allow_commands, a.timeout)
        with prepared(source, job.get("guide", ""), job.get("section", ""), job.get("ref", "")) as (project, guide, steps):
            if not _ask(question(source, guide, steps, project)):
                return {"ok": False, "source": source, "summary": "The person said no, so nothing was run"}
            return execute(source, guide, steps, project, a.timeout, _show)
    except GuideError as error:
        return {"ok": False, "summary": f"Could not run: {error}"}


def _send(a) -> int:
    from . import jobs

    job = {k: v for k, v in (("source", a.source), ("task", a.task), ("guide", a.guide),
                             ("section", a.section), ("ref", a.ref)) if v}
    print(f"Job sent: {jobs.send_job(a.repo, job)}")
    return 0


def _result(a) -> int:
    from . import jobs

    print(jobs.read_result(a.repo, a.name))
    return 0


def _jobs(a) -> int:
    from . import jobs

    while True:
        folder = jobs.sync(a.repo)
        found = jobs.waiting(folder)
        if not found and not a.watch:
            print("No jobs waiting.")
        for name, job in found:
            print(f"\nJob: {name}")
            report = _do_job(a, name, job)
            print(report["summary"])
            jobs.send_result(folder, name, report)
            print("Result sent.")
        if not a.watch:
            return 0
        time.sleep(30)


def main(argv=None) -> int:
    for stream in (sys.stdout, sys.stderr):  # Windows screens often cannot show some signs without this
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    p = argparse.ArgumentParser(prog="naom-chat-vscode-loop", description="Let a cloud AI agent get work done on this computer, with your yes.")
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="action", required=True)
    for name, does, about in (("list", _list, "show the commands in a guide, without running them"),
                              ("check", _run, "run the commands in a guide and report what works")):
        s = sub.add_parser(name, help=about)
        s.set_defaults(does=does)
        s.add_argument("source", nargs="?", default=".", help="a folder, or a public GitHub repo as OWNER/REPO")
        s.add_argument("--guide", default="", help="the guide file (default: HOW-TO-USE.md, then README.md)")
        s.add_argument("--section", default="", help="only the part under this heading")
        s.add_argument("--ref", default="", help="a branch, tag or commit")
        if name == "check":
            s.add_argument("--timeout", type=int, default=300, help="seconds allowed for each command (default 300)")
            s.add_argument("--yes", action="store_true", help="do not ask first; for your own projects and CI only")
            s.add_argument("-o", "--output", default="", help="save the report as .md or .json")
    s = sub.add_parser("jobs", help="run jobs left in a private GitHub repo and send the results back")
    s.set_defaults(does=_jobs)
    s.add_argument("repo", help="the jobs repo, as OWNER/REPO")
    s.add_argument("--watch", action="store_true", help="keep looking for new jobs")
    s.add_argument("--timeout", type=int, default=900, help="seconds allowed for each task or command (default 900)")
    s.add_argument("--allow-commands", action="store_true",
                   help="let Claude run commands on this computer, not only read and edit the copy")
    s = sub.add_parser("send", help="leave a job for the other computer")
    s.set_defaults(does=_send)
    s.add_argument("repo", help="the jobs repo, as OWNER/REPO")
    s.add_argument("source", help="the public GitHub repo to work on, as OWNER/REPO")
    s.add_argument("--task", default="", help="what Claude should do there; without it, the guide is checked")
    s.add_argument("--guide", default="")
    s.add_argument("--section", default="")
    s.add_argument("--ref", default="")
    s = sub.add_parser("result", help="read the result of a job")
    s.set_defaults(does=_result)
    s.add_argument("repo", help="the jobs repo, as OWNER/REPO")
    s.add_argument("name", help="the job name that send showed")
    s = sub.add_parser("mcp", help="start the MCP server (your AI app does this for you)")
    s.set_defaults(does=lambda a: __import__("naom_chat_vscode_loop.server", fromlist=["main"]).main() or 0)
    a = p.parse_args(argv)
    try:
        return a.does(a)
    except GuideError as error:
        print(f"Stopped: {error}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("\nStopped by you.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    sys.exit(main())
