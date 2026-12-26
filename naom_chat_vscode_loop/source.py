"""Get a clean copy of the project to test, so the original is never touched."""

import io
import re
import shutil
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

GITHUB = re.compile(r"^(?:https://github\.com/)?([\w.-]+)/([\w.-]+?)(?:\.git)?/?$")
LEAVE_OUT = shutil.ignore_patterns(".git", ".venv", "venv", "node_modules", "__pycache__", ".env")


class GuideError(Exception):
    """A problem the person can fix. Shown without a stack trace."""


def copy_project(source: str, target: Path, ref: str = "") -> Path:
    """Copy a local folder, or download a public GitHub repo, into the target folder."""
    local = Path(source).expanduser()
    if local.is_dir():
        project = target / local.resolve().name
        shutil.copytree(local, project, ignore=LEAVE_OUT, symlinks=True)
        return project
    match = GITHUB.match(source)
    if not match:
        raise GuideError(f"Not a folder or a GitHub repo: {source}")
    owner, repo = match.groups()
    if ref and not re.fullmatch(r"[\w./-]+", ref):
        raise GuideError(f"Not a branch, tag or commit: {ref}")
    url = f"https://github.com/{owner}/{repo}/archive/{ref or 'HEAD'}.zip"
    try:
        with urllib.request.urlopen(url, timeout=60) as reply:
            data = reply.read()
    except urllib.error.HTTPError as error:
        raise GuideError(f"Could not download {owner}/{repo} ({error.code}). Is the repo public?") from None
    except OSError as error:
        raise GuideError(f"Could not reach GitHub: {error}") from None
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        top = archive.namelist()[0].split("/")[0]
        archive.extractall(target)
    project = target / repo
    (target / top).rename(project)
    return project


def find_guide(project: Path, guide: str = "") -> Path:
    """Use the guide that was named, or the usual ones."""
    if guide:
        path = (project / guide).resolve()
        if not path.is_relative_to(project.resolve()):
            raise GuideError("The guide must be inside the project.")
        if not path.is_file():
            raise GuideError(f"No such guide in the project: {guide}")
        return path
    for name in ("HOW-TO-USE.md", "docs/HOW-TO-USE.md", "README.md", "readme.md"):
        if (project / name).is_file():
            return project / name
    raise GuideError("No HOW-TO-USE.md or README.md found. Name the guide with --guide.")
