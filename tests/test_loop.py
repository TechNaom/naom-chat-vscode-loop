import json
import os
import shutil
import subprocess
import sys

import anyio
import pytest
from mcp import Client, StdioServerParameters
from mcp.types import ElicitResult

from naom_chat_vscode_loop import check, jobs, runner, task
from naom_chat_vscode_loop.cli import main
from naom_chat_vscode_loop.guide import read_steps, this_system
from naom_chat_vscode_loop.runner import run_steps
from naom_chat_vscode_loop.source import GuideError, copy_project, find_guide

SHELL = "powershell" if this_system() == "windows" else "bash"
PY = sys.executable.replace("\\", "/")
CALL = "& " if SHELL == "powershell" else ""


def block(*lines, shell=SHELL):
    return f"```{shell}\n" + "\n".join(lines) + "\n```\n"


def py(code):
    return f"{CALL}'{PY}' -c \"{code}\""


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.setattr(check, "HOME", tmp_path / "home")
    monkeypatch.setattr(jobs, "HOME", tmp_path / "home")


@pytest.fixture
def project(tmp_path):
    folder = tmp_path / "my project"  # a space, because people have them
    folder.mkdir()
    return folder


def run(project, text, **more):
    return run_steps(read_steps(text), project, **more)


def test_reads_commands_and_sample_output():
    steps = read_steps("# Start\n\n```console\n$ echo one\none\n$ echo two \\\n  three\n```\n```python\nprint(1)\n```\n", "linux")
    assert [s.command for s in steps] == ["echo one", "echo two \\\n  three"]
    assert steps[0].line == 4 and steps[0].heading == "Start"


def test_keeps_a_heredoc_and_an_indented_block_together():
    steps = read_steps("1. Do it:\n\n   ```bash\n   cat <<EOF > a.txt\n   # kept\n   EOF\n   cat a.txt\n   ```\n", "linux")
    assert [s.command for s in steps] == ["cat <<EOF > a.txt\n# kept\nEOF", "cat a.txt"]


def test_picks_the_steps_for_this_system():
    text = "**On Windows**\n\n```powershell\na\n```\n\n**On Mac or Linux**\n\n```bash\nb\n```\n\nThen check it:\n\n```bash\nc\n```\n"
    runs = lambda system: [s.command for s in read_steps(text, system) if not s.skip]  # noqa: E731
    assert runs("windows") == ["a", "c"]
    assert runs("mac") == runs("linux") == ["b", "c"]


def test_skips_values_to_fill_in_and_limits_to_a_section():
    text = "# A\n```bash\ncd <your folder>\nls\n```\n# B\n## C\n```bash\npwd\n```\n"
    assert [bool(s.skip) for s in read_steps(text, "linux")] == [True, False, False]
    assert [s.command for s in read_steps(text, "linux", section="b")] == ["pwd"]


def test_folder_and_settings_carry_over(project):
    (project / "sub").mkdir()
    setting = '$env:COLOUR = "blue"' if SHELL == "powershell" else "export COLOUR=blue"
    results = run(project, block("cd sub", setting, py("import os; print(os.getcwd(), os.environ['COLOUR'])")))
    assert [r.status for r in results] == ["passed"] * 3, results
    assert "sub blue" in results[-1].output


def test_goes_back_to_the_main_folder_when_the_guide_says_so(project):
    (project / "sub").mkdir()
    show = py("import os; print(os.path.basename(os.getcwd()))")
    results = run(project, block("cd sub", show) + "\nFrom the main folder:\n\n" + block(show))
    assert [r.output for r in results[1:]] == ["sub", "my project"]


def test_uses_its_own_clean_python(project):
    results = run(project, block("python -c \"import sys; print(sys.prefix)\"", "python -c \"import pytest\""))
    assert "ncvl-python" in results[0].output
    assert results[1].status == "failed"  # the guide never installed it


def test_skip_note():
    text = "<!-- guide-check: skip -->\n```bash\nmain-menu\n```\nNext:\n```bash\nls\n```\n"
    assert [s.skip != "" for s in read_steps(text, "linux")] == [True, False]


def test_a_failure_stops_the_rest_and_shows_the_error(project):
    results = run(project, block(py("print('ok')"), py("import nothing_here"), py("print('never')")))
    assert [r.status for r in results] == ["passed", "failed", "not reached"]
    assert "nothing_here" in results[1].output
    assert "breaks at step 2" in runner.summary(results)


def test_a_program_that_asks_a_question_is_not_a_failure(project):
    results = run(project, block(py("input('Your name? ')")))
    assert results[0].status == "needs you"


def test_a_missing_program_fails(project):
    assert run(project, block("no-such-program-here --go"))[0].status == "failed"


def test_a_server_is_stopped_with_everything_it_started(project):
    # The file would be written after the stop if the program were still alive
    code = "import time; time.sleep(6); open('alive.txt','w').close()"
    result = run(project, block(py(code)), timeout=3)[0]
    assert result.status == "still running"
    import time

    time.sleep(5)
    assert not (project / "alive.txt").exists()


def test_passwords_do_not_reach_commands_or_reports(project, monkeypatch):
    monkeypatch.setenv("MY_API_KEY", "abc12345secret")
    (project / "s.txt").write_text("abc12345secret ghp_" + "a" * 36)
    results = run(project, block(py("import os; print('MY_API_KEY' in os.environ)"), py("print(open('s.txt').read())")))
    assert results[0].output == "False"
    assert results[1].output == "[hidden] [hidden]"


def test_original_project_is_not_touched(project, tmp_path):
    (project / "README.md").write_text("x")
    (project / ".env").write_text("KEY=1")
    copy = copy_project(str(project), tmp_path / "copy")
    assert (copy / "README.md").exists() and not (copy / ".env").exists()
    assert find_guide(copy).name == "README.md"
    with pytest.raises(GuideError):
        find_guide(copy, "../../outside.md")
    with pytest.raises(GuideError):
        copy_project("not a repo", tmp_path)


def test_command_asks_first(project, monkeypatch, capsys):
    (project / "README.md").write_text(block(py("open('made.txt','w').close()")), encoding="utf-8")
    monkeypatch.setattr("builtins.input", lambda _: "")
    assert main(["check", str(project)]) == 2
    assert "Nothing was run" in capsys.readouterr().out
    monkeypatch.setattr("builtins.input", lambda _: "yes")
    report = project.parent / "report.json"
    assert main(["check", str(project), "-o", str(report)]) == 0
    assert json.loads(report.read_text(encoding="utf-8"))["ok"]
    assert not (project / "made.txt").exists()


def test_a_changed_project_needs_a_new_yes(project):
    (project / "README.md").write_text(block("echo hi"))
    before = check.fingerprint(project)
    (project / "setup.sh").write_text("anything")
    assert check.fingerprint(project) != before


def git(*args, cwd):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=cwd, check=True, capture_output=True)


@pytest.fixture
def queue(tmp_path, project, monkeypatch):
    """An empty jobs repo, and a project that stands in for the one on GitHub."""
    for key in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{key}_NAME", "t")
        monkeypatch.setenv(f"GIT_{key}_EMAIL", "t@t")
    remote, seed = tmp_path / "remote.git", tmp_path / "seed"
    git("init", "--bare", "-b", "main", str(remote), cwd=tmp_path)
    git("init", "-b", "main", str(seed), cwd=tmp_path)
    git("commit", "--allow-empty", "-m", "start", cwd=seed)
    git("push", str(remote), "main", cwd=seed)
    copy = lambda source, target, ref: copy_project(str(project), target)  # noqa: E731
    monkeypatch.setattr(check, "copy_project", copy)
    monkeypatch.setattr(task, "copy_project", copy)
    monkeypatch.setattr("builtins.input", lambda _: "yes")
    return str(remote)


def test_guide_job_goes_out_and_result_comes_back(project, queue):
    (project / "README.md").write_text(block(py("print('hi')")), encoding="utf-8")
    name = jobs.send_job(queue, {"source": "TechNaom/demo"})
    assert "No result yet" in jobs.read_result(queue, name)
    assert main(["jobs", queue]) == 0
    assert "Every step that ran here worked" in jobs.read_result(queue, name)
    assert jobs.waiting(jobs.sync(queue)) == []


@pytest.fixture
def no_git_name(tmp_path, monkeypatch):
    """A computer where nobody has told Git their name."""
    config = tmp_path / "gitconfig"
    config.write_text("[user]\n\tuseConfigOnly = true\n")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(config))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    for name in ("AUTHOR", "COMMITTER"):
        monkeypatch.delenv(f"GIT_{name}_NAME", raising=False)
        monkeypatch.delenv(f"GIT_{name}_EMAIL", raising=False)
    monkeypatch.delenv("EMAIL", raising=False)


def test_result_is_sent_when_git_has_no_name(queue, no_git_name):
    name = jobs.send_job(queue, {"source": "a/b"})
    jobs.send_result(jobs.sync(queue), name, {"summary": "Done"})
    assert "Done" in jobs.read_result(queue, name)


def test_a_result_saved_but_not_sent_goes_out_next_time(queue, no_git_name, tmp_path):
    name = jobs.send_job(queue, {"source": "a/b"})
    folder = jobs.sync(queue)
    (folder / "results").mkdir()
    (folder / "results" / f"{name}.json").write_text("{}")
    git("add", "results", cwd=folder)  # an older version stopped here
    jobs.sync(queue)
    git("clone", queue, str(tmp_path / "other"), cwd=tmp_path)
    assert (tmp_path / "other" / "results" / f"{name}.json").exists()


def test_a_brand_new_empty_jobs_repo_works(queue, tmp_path):
    empty = tmp_path / "empty.git"
    git("init", "--bare", "-b", "main", str(empty), cwd=tmp_path)
    assert jobs.waiting(jobs.sync(str(empty))) == [] == jobs.waiting(jobs.sync(str(empty)))
    first = jobs.send_job(str(empty), {"source": "TechNaom/demo"})
    second = jobs.send_job(str(empty), {"source": "TechNaom/demo"})
    assert [name for name, _ in jobs.waiting(jobs.sync(str(empty)))] == sorted([first, second])


def test_bad_jobs_are_refused(queue):
    for bad in ({"source": "TechNaom/demo", "command": "rm -rf /"}, {"source": "C:/Users"}, {"source": "a/b", "task": "x", "guide": "y"}):
        with pytest.raises(GuideError):
            jobs.send_job(queue, bad)


def stand_in_claude(tmp_path, monkeypatch):
    """A small program called claude, so the test needs no account."""
    programs = tmp_path / "programs"
    programs.mkdir()
    script = programs / "fake.py"
    script.write_text("import sys\nopen('new.txt', 'w').write('made here')\n"
                      "print('ARGS', *sys.argv[1:])\nprint('TASK', sys.stdin.buffer.read().decode('utf-8').upper())\n")
    if os.name == "nt":
        (programs / "claude.cmd").write_text(f'@"{sys.executable}" "{script}" %*\n')
    else:
        (programs / "claude").write_text(f'#!/bin/sh\nexec "{sys.executable}" "{script}" "$@"\n')
        (programs / "claude").chmod(0o755)
    monkeypatch.setenv("PATH", str(programs) + os.pathsep + os.environ["PATH"])


def test_task_goes_to_claude_here_and_comes_back(project, queue, tmp_path, monkeypatch):
    stand_in_claude(tmp_path, monkeypatch)
    (project / "README.md").write_text("hello")
    name = jobs.send_job(queue, {"source": "TechNaom/demo", "task": 'fix "this"\nand & that'})
    assert main(["jobs", queue]) == 0
    result = jobs.read_result(queue, name)
    assert 'FIX "THIS"\nAND & THAT' in result.replace("\r", "")
    assert "+made here" in result and "allowedTools" not in result
    assert not (project / "new.txt").exists()
    name = jobs.send_job(queue, {"source": "TechNaom/demo", "task": "x"})
    assert main(["jobs", queue, "--allow-commands"]) == 0
    assert "allowedTools" in jobs.read_result(queue, name)


def test_task_does_not_run_when_the_person_says_no(project, queue, tmp_path, monkeypatch):
    stand_in_claude(tmp_path, monkeypatch)
    monkeypatch.setattr("builtins.input", lambda _: "")
    name = jobs.send_job(queue, {"source": "TechNaom/demo", "task": "x"})
    assert main(["jobs", queue]) == 0
    assert "said no" in jobs.read_result(queue, name) and "TASK" not in jobs.read_result(queue, name)


@pytest.mark.parametrize("mode", ["auto", "legacy"])  # the newest MCP version, and older apps
@pytest.mark.parametrize("answer, expected", [("yes", "Every step that ran here worked"), ("no", "said no"), (None, "cannot show")])
def test_mcp_server(project, tmp_path, mode, answer, expected):
    (project / "README.md").write_text(block(py("print('hi')")), encoding="utf-8")
    seen = []

    async def reply(context, params):
        seen.append(params.message)
        return ElicitResult(action="accept", content={"run": answer == "yes"})

    async def go():
        home = {"HOME": str(tmp_path), "USERPROFILE": str(tmp_path)}
        params = StdioServerParameters(command=sys.executable, args=["-m", "naom_chat_vscode_loop.cli", "mcp"],
                                       env={**os.environ, **home})
        async with Client(params, elicitation_callback=reply if answer else None, mode=mode) as client:
            assert {t.name for t in (await client.list_tools()).tools} == {
                "list_steps", "check_guide", "last_report", "send_job", "job_result"}
            listed = await client.call_tool("list_steps", {"source": str(project)})
            assert "print('hi')" in listed.content[0].text
            return (await client.call_tool("check_guide", {"source": str(project)})).content[0].text

    text = anyio.run(go)
    assert expected in text
    assert bool(seen) == bool(answer) and all("print('hi')" in s for s in seen)


@pytest.mark.skipif(not shutil.which("pwsh"), reason="needs PowerShell")
def test_powershell(project):
    (project / "sub").mkdir()
    text = block("cd sub", '$env:COLOUR = "blue"', 'Write-Output "$env:COLOUR ₹"', "Get-Item nothing-here", shell="powershell")
    results = run_steps(read_steps(text, "windows"), project, system="windows")
    assert [r.status for r in results] == ["passed", "passed", "passed", "failed"], results
    assert "blue ₹" in results[2].output
