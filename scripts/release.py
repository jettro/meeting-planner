"""Release the demo: one version everywhere, the changelog, a commit and a tag (design_versioning.md).

    uv run python scripts/release.py major|minor|patch [--preflight]

Run through `make release-major|minor|patch`, which runs this with `--preflight`, then
`make check` and `make gui-build`, then the release itself. It refuses unless it is on `main`
with no uncommitted changes and something is written under *Unreleased* in `CHANGELOG.md`. A
patch with a *Stored teams* entry is refused too, unless `ALLOW_STORED_CHANGE=1` (R3). It never
pushes; it prints the command.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
import tomllib
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHANGELOG = ROOT / "CHANGELOG.md"
GUI = ROOT / "gui"
KINDS = ("major", "minor", "patch")
UNRELEASED = "## [Unreleased]"
STORED_TEAMS = "### Stored teams"
_VERSION = re.compile(r"^(\d+)\.(\d+)\.(\d+)$")


class ReleaseError(RuntimeError):
    """Something a person has to fix before this can be a release."""


def next_version(current: str, kind: str) -> str:
    """The version after `current` for a release of `kind`."""
    match = _VERSION.match(current)
    if not match:
        raise ReleaseError(f"{current!r} is not a plain x.y.z version")
    major, minor, patch = (int(part) for part in match.groups())
    if kind == "major":
        return f"{major + 1}.0.0"
    if kind == "minor":
        return f"{major}.{minor + 1}.0"
    if kind == "patch":
        return f"{major}.{minor}.{patch + 1}"
    raise ReleaseError(f"a release is one of {', '.join(KINDS)}, not {kind!r}")


def unreleased(changelog: str) -> str:
    """The text under *Unreleased*, up to the next release heading."""
    start = changelog.find(UNRELEASED)
    if start == -1:
        raise ReleaseError(f"CHANGELOG.md has no '{UNRELEASED}' heading")
    body = changelog[start + len(UNRELEASED) :]
    following = re.search(r"^## \[", body, flags=re.MULTILINE)
    return (body[: following.start()] if following else body).strip()


def _sections(text: str) -> dict[str, str]:
    """`### Heading` -> its text; the text before the first heading under ''."""
    parts = re.split(r"^(### .+)$", text, flags=re.MULTILINE)
    sections = {"": parts[0].strip()}
    for heading, body in zip(parts[1::2], parts[2::2], strict=True):
        sections[heading.strip()] = body.strip()
    return sections


def has_content(section: str) -> bool:
    """Whether anything is written under *Unreleased*, not just empty headings."""
    return any(body for body in _sections(section).values())


def touches_stored_teams(section: str) -> bool:
    """Whether *Unreleased* says something under *Stored teams*."""
    return bool(_sections(section).get(STORED_TEAMS))


def stamp(changelog: str, version: str, day: date) -> str:
    """*Unreleased* becomes the release, with a fresh empty *Unreleased* above it."""
    return changelog.replace(UNRELEASED, f"{UNRELEASED}\n\n## [{version}] - {day.isoformat()}", 1)


def workspace_members() -> list[str]:
    """The uv workspace's package names, read from each member's pyproject.toml."""
    root = tomllib.loads((ROOT / "pyproject.toml").read_text())
    names = []
    for pattern in root["tool"]["uv"]["workspace"]["members"]:
        for path in sorted(ROOT.glob(pattern)):
            if (path / "pyproject.toml").is_file():
                names.append(tomllib.loads((path / "pyproject.toml").read_text())["project"]["name"])
    return names


def current_version() -> str:
    version: str = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]
    return version


def _run(*args: str, cwd: Path = ROOT) -> str:
    return subprocess.run(args, cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


def preflight(kind: str, changelog: str) -> None:
    branch = _run("git", "rev-parse", "--abbrev-ref", "HEAD")
    if branch != "main":
        raise ReleaseError(f"releases are cut from main, and this is {branch!r}")
    if _run("git", "status", "--porcelain", "--untracked-files=no"):
        raise ReleaseError("there are uncommitted changes; commit or stash them first")
    section = unreleased(changelog)
    if not has_content(section):
        raise ReleaseError("nothing is written under Unreleased in CHANGELOG.md")
    if kind == "patch" and touches_stored_teams(section) and os.environ.get("ALLOW_STORED_CHANGE") != "1":
        raise ReleaseError(
            "a patch changes nothing that is stored, but Unreleased has a Stored teams entry. "
            "Make it a minor, or set ALLOW_STORED_CHANGE=1 if this patch really must"
        )


def release(kind: str) -> str:
    changelog = CHANGELOG.read_text()
    preflight(kind, changelog)
    version = next_version(current_version(), kind)

    _run("uv", "version", version, "--frozen")
    for name in workspace_members():
        _run("uv", "version", version, "--package", name, "--frozen")
    _run("uv", "lock")
    _run("npm", "version", version, "--no-git-tag-version", "--allow-same-version", cwd=GUI)
    _run("uv", "sync", "--all-packages")  # the venv's package metadata is where the version is read
    CHANGELOG.write_text(stamp(changelog, version, date.today()))

    _run("git", "add", "-u")
    _run("git", "commit", "-m", f"Release {version}")
    _run("git", "tag", "-a", f"v{version}", "-m", f"Release {version}")
    return version


def main(argv: list[str]) -> int:
    only_check = "--preflight" in argv
    args = [arg for arg in argv if arg != "--preflight"]
    if len(args) != 1 or args[0] not in KINDS:
        print(f"usage: release.py {'|'.join(KINDS)} [--preflight]", file=sys.stderr)
        return 2
    try:
        if only_check:
            preflight(args[0], CHANGELOG.read_text())
            return 0
        version = release(args[0])
    except ReleaseError as exc:
        print(f"Not released: {exc}.", file=sys.stderr)
        return 1
    print(f"Released {version}: commit and tag v{version} are local.")
    print(f"Push them with: git push origin main v{version}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
