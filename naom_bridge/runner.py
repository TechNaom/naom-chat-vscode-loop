"""Run the steps one by one, like a person typing them into one terminal."""

import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import venv
from dataclasses import asdict, dataclass
from pathlib import Path

from .guide import CMD, POWERSHELL, Step, this_system
from .source import GuideError

SECRET_NAME = re.compile(r"key|token|secret|passw|credential|cookie|auth", re.I)
SECRET_VALUE = re.compile(
    r"\b(?:gh[pousr]_\w{20,}|github_pat_\w{20,}|sk-[\w-]{16,}|AKIA[0-9A-Z]{16}|AIza[\w-]{30,}|xox[abprs]-[\w-]{10,})"
)
KEEP = 4000  # characters of output kept for each step


@dataclass
class Result:
    number: int
    command: str
    line: int
    heading: str
    status: str  # passed, failed, needs you, still running, skipped, not reached
    seconds: float = 0.0
    exit_code: int | None = None
    output: str = ""
    reason: str = ""


def clean_environment() -> dict:
    """The person's environment without anything that looks like a password or key."""
    return {k: v for k, v in os.environ.items() if not SECRET_NAME.search(k)}


def hide_secrets(text: str) -> str:
    for name, value in os.environ.items():
        if SECRET_NAME.search(name) and len(value) >= 8:
            text = text.replace(value, "[hidden]")
    return SECRET_VALUE.sub("[hidden]", text)


def _shell(language: str, system: str) -> str:
    if language in CMD:
        return "cmd"
    if language in POWERSHELL or system == "windows":  # a beginner on Windows opens PowerShell
        return shutil.which("powershell") or shutil.which("pwsh") or "powershell"
    return shutil.which("bash") or "sh"


def _script(step: Step, shell: str, work: Path):
    """Wrap the command so the folder and settings it leaves behind carry over to the next one."""
    cwd, env = work / "cwd", work / "env.json"
    if shell == "cmd":
        path = work / "step.bat"
        text = f"@echo off\r\n{step.command}\r\nset NGC=%ERRORLEVEL%\r\ncd > \"{cwd}\"\r\nexit /b %NGC%\r\n"
        path.write_text(text, encoding="utf-8")
        return ["cmd", "/d", "/c", str(path)]
    if "powershell" in Path(shell).name.lower() or "pwsh" in Path(shell).name.lower():
        path = work / "step.ps1"
        quote = lambda p: "'" + str(p).replace("'", "''") + "'"  # noqa: E731
        path.write_text(
            "$global:LASTEXITCODE = 0\n$ngc = 0\n"
            "try {\n" + step.command + "\n"
            "if (-not $?) { $ngc = 1 }\nif ($LASTEXITCODE) { $ngc = $LASTEXITCODE }\n"
            "} catch { Write-Host $_; $ngc = 1 }\n"
            f"[IO.File]::WriteAllText({quote(cwd)}, (Get-Location).ProviderPath)\n"
            "$all = @{}; Get-ChildItem env: | ForEach-Object { $all[$_.Name] = $_.Value }\n"
            f"[IO.File]::WriteAllText({quote(env)}, ($all | ConvertTo-Json -Compress))\n"
            "exit $ngc\n",
            encoding="utf-8-sig",  # Windows PowerShell needs the mark to read other scripts correctly
        )
        return [shell, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", str(path)]
    path = work / "step.sh"
    path.write_text(
        f"{step.command}\nngc=$?\npwd > '{cwd}'\n"
        f"'{sys.executable}' -c 'import json,os,sys; json.dump(dict(os.environ), open(sys.argv[1], \"w\"))' '{env}'\n"
        "exit $ngc\n",
        encoding="utf-8",
    )
    return [shell, str(path)]


def _stop(process: subprocess.Popen):
    """Stop the command and everything it started."""
    if os.name == "nt":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(process.pid)], capture_output=True)
    else:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass


def _own_python(folder: Path, env: dict):
    """A new, empty Python for this check. It keeps the person's own Python clean,
    and shows when a guide forgets to install something."""
    venv.create(folder, with_pip=True)
    programs = folder / ("Scripts" if os.name == "nt" else "bin")
    path = next((k for k in env if k.upper() == "PATH"), "PATH")
    env[path] = str(programs) + os.pathsep + env.get(path, "")
    env["VIRTUAL_ENV"] = str(folder)


def run_steps(steps: list, project: Path, timeout: int = 300, system: str = "", on_step=None) -> list:
    """Run the steps in order. After the first failure the rest are not run, because they depend on it."""
    system = system or this_system()
    here, env, results, stopped = project, clean_environment(), [], False
    env["PYTHONIOENCODING"] = "utf-8"
    env.pop("PYTHONPATH", None)
    if any(re.match(r"\s*(python|pip)", s.command) and not s.skip for s in steps):
        _own_python(project.parent / "naom-bridge-python", env)
    for step in steps:
        base = dict(number=step.number, command=step.command, line=step.line, heading=step.heading)
        if step.skip or stopped:
            result = Result(**base, status="skipped" if step.skip else "not reached",
                            reason=step.skip or "an earlier step failed")
        else:
            here = project if step.restart else here
            result = _run_one(step, base, here, env, timeout, system)
            here, env = result[1], result[2]
            result = result[0]
            stopped = result.status == "failed"
        results.append(result)
        if on_step:
            on_step(result)
    return results


def _run_one(step, base, here, env, timeout, system):
    with tempfile.TemporaryDirectory(prefix="ngc-", ignore_cleanup_errors=True) as folder:
        work, started = Path(folder), time.monotonic()
        out = work / "output"
        try:
            with out.open("wb") as sink:
                process = subprocess.Popen(
                    _script(step, _shell(step.language, system), work), cwd=here, env=env,
                    stdin=subprocess.DEVNULL, stdout=sink, stderr=subprocess.STDOUT,
                    start_new_session=os.name != "nt",
                )
                try:
                    code = process.wait(timeout)
                except (subprocess.TimeoutExpired, KeyboardInterrupt) as stop:
                    _stop(process)
                    process.wait()
                    if isinstance(stop, KeyboardInterrupt):
                        raise
                    code = None
        except FileNotFoundError as error:
            return Result(**base, status="failed", reason=f"No shell to run this: {error.filename}"), here, env
        text = hide_secrets(out.read_bytes().decode("utf-8", "replace")).strip()
        if len(text) > KEEP:
            text = "...\n" + text[-KEEP:]
        result = Result(**base, status="passed" if code == 0 else "failed", exit_code=code,
                        seconds=round(time.monotonic() - started, 1), output=text)
        if code is None:
            result.status, result.reason = "still running", f"stopped after {timeout} seconds; a server, or too slow"
        elif code and re.search(r"EOFError|EOF when reading|NonInteractive|not a (?:TTY|terminal)", text):
            result.status, result.reason = "needs you", "it waits for someone to type"
        if (work / "cwd").exists():
            here = Path((work / "cwd").read_text(encoding="utf-8", errors="replace").strip() or here)
        if (work / "env.json").exists():
            env = {k: str(v) for k, v in json.loads((work / "env.json").read_text(encoding="utf-8-sig")).items()}
        return result, here, env


def summary(results: list) -> str:
    """The one-line answer."""
    count = {s: sum(r.status == s for r in results) for s in ("passed", "failed", "still running", "needs you")}
    if not sum(count.values()):
        return "Nothing to run on this system"
    if count["failed"]:
        bad = next(r for r in results if r.status == "failed")
        return f"The guide breaks at step {bad.number} (line {bad.line})"
    if count["still running"] or count["needs you"]:
        return "No step failed, but some need you to look at them"
    return "Every step that ran here worked"


def as_dict(results: list) -> list:
    return [asdict(r) for r in results]


__all__ = ["GuideError", "Result", "run_steps", "summary", "as_dict"]
