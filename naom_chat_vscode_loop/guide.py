"""Read a Markdown guide and list the commands in it."""

import platform
import re
from dataclasses import dataclass

POWERSHELL = {"powershell", "pwsh", "ps1"}
CMD = {"cmd", "bat", "batch"}
UNIX = {"bash", "sh", "shell", "zsh", "console", "shell-session"}
OS_WORDS = {
    "windows": r"\bwindows\b|\bpowershell\b",
    "mac": r"\bmac(?:os)?\b",
    "linux": r"\blinux\b",
}
PLACEHOLDER = re.compile(r"<[a-z][\w ./-]*>|\byour[-_]\w+|\bYOUR_\w+|https?://example\.com", re.I)
RESTART = re.compile(r"new terminal|(?:main|project|root|top|extracted) (?:folder|directory)", re.I)
SKIP_NOTE = re.compile(r"<!--\s*guide-check:\s*skip\s*-->", re.I)


@dataclass
class Step:
    number: int
    command: str
    language: str
    line: int
    heading: str
    restart: bool = False  # the guide sends the reader back to the main folder here
    skip: str = ""  # why this step is not run here; empty means it runs


def this_system() -> str:
    return {"Windows": "windows", "Darwin": "mac"}.get(platform.system(), "linux")


def _named_systems(text: str) -> set:
    return {name for name, words in OS_WORDS.items() if re.search(words, text, re.I)}


def _commands(body: list, language: str) -> list:
    """Split a code block into commands, keeping multi-line commands together."""
    prompts = any(l.lstrip().startswith("$ ") for _, l in body)
    joiner = "`" if language in POWERSHELL else "^" if language in CMD else "\\"
    out, current, start, heredoc = [], [], 0, ""
    for number, raw in body:
        line = raw.rstrip()
        if heredoc:
            current.append(raw)
            if line.strip() == heredoc:
                out.append((start, "\n".join(current)))
                current, heredoc = [], ""
            continue
        if not current:
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            if prompts:  # lines without "$ " are sample output
                if not line.lstrip().startswith("$ "):
                    continue
                line = line.lstrip()[2:]
            start = number
        current.append(line)
        opened = re.search(r"<<-?\s*['\"]?(\w+)['\"]?", line)
        if opened and language in UNIX | {""}:
            heredoc = opened[1]
        elif not line.endswith(joiner):
            out.append((start, "\n".join(current)))
            current = []
    if current:
        out.append((start, "\n".join(current)))
    return out


def read_steps(text: str, system: str = "", section: str = "") -> list:
    """List every command in the guide. Steps for other systems are kept, marked as skipped."""
    system = system or this_system()
    steps, headings, context = [], [], ""
    fence, language, body, indent = "", "", [], 0
    in_section = not section
    for number, line in enumerate(text.splitlines(), 1):
        if fence:
            if re.match(rf"\s*{re.escape(fence)}\s*$", line):
                fence = ""
                if in_section and language in POWERSHELL | CMD | UNIX:
                    heading = headings[-1][1] if headings else ""
                    # The closest hint wins: the text just above, and then the heading
                    named = _named_systems(context) or _named_systems(heading)
                    if language in POWERSHELL | CMD:
                        named = {"windows"}
                    first = True
                    for start, command in _commands(body, language):
                        skip = "marked as skip in the guide" if SKIP_NOTE.search(context) else ""
                        if named and system not in named:
                            skip = "for " + " or ".join(sorted(named))
                        elif not skip and PLACEHOLDER.search(command):
                            skip = "has a value to fill in"
                        restart = first and bool(RESTART.search(context))
                        first = False
                        steps.append(Step(len(steps) + 1, command, language, start, heading, restart, skip))
                context = ""
            else:
                body.append((number, line[indent:] if not line[:indent].strip() else line))
            continue
        opened = re.match(r"(\s*)(`{3,}|~{3,})\s*([\w-]*)", line)
        if opened:
            indent, fence, language, body = len(opened[1]), opened[2], opened[3].lower(), []
            continue
        title = re.match(r"(#{1,6})\s+(.*?)\s*#*$", line)
        if title:
            level = len(title[1])
            headings = [h for h in headings if h[0] < level] + [(level, title[2])]
            context = ""
            if section:
                in_section = any(section.lower() in h[1].lower() for h in headings)
        elif line.strip():
            context = line if not SKIP_NOTE.search(context) else context + line
    return steps
