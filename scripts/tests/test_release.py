"""The release script's arithmetic and changelog handling (design_versioning.md R2-R6)."""

from __future__ import annotations

import importlib.util
import sys
from datetime import date
from pathlib import Path

import pytest

_PATH = Path(__file__).resolve().parent.parent / "release.py"
_spec = importlib.util.spec_from_file_location("release", _PATH)
assert _spec and _spec.loader
release = importlib.util.module_from_spec(_spec)
sys.modules["release"] = release
_spec.loader.exec_module(release)

CHANGELOG = """# Changelog

Intro.

## [Unreleased]

### Added

- A thing.

### Stored teams

## [1.0.0] - 2026-12-05

### Stored teams

- Old teams carry no stamp.
"""


@pytest.mark.parametrize(
    ("current", "kind", "expected"),
    [
        ("0.1.0", "major", "1.0.0"),
        ("1.0.0", "minor", "1.1.0"),
        ("1.1.0", "patch", "1.1.1"),
        ("1.1.1", "minor", "1.2.0"),
        ("1.2.3", "major", "2.0.0"),
    ],
)
def test_next_version(current: str, kind: str, expected: str) -> None:
    assert release.next_version(current, kind) == expected


def test_next_version_refuses_what_it_cannot_count() -> None:
    with pytest.raises(release.ReleaseError):
        release.next_version("1.0", "minor")
    with pytest.raises(release.ReleaseError):
        release.next_version("1.0.0", "hotfix")


def test_unreleased_stops_at_the_previous_release() -> None:
    section = release.unreleased(CHANGELOG)
    assert "A thing." in section
    assert "Old teams" not in section


def test_empty_headings_are_not_content() -> None:
    assert not release.has_content("### Added\n\n### Stored teams\n")
    assert release.has_content("### Fixed\n\n- A bug.\n")


def test_an_empty_stored_teams_heading_touches_nothing() -> None:
    assert not release.touches_stored_teams(release.unreleased(CHANGELOG))
    assert release.touches_stored_teams("### Stored teams\n\n- Converted on restore.\n")


def test_stamp_keeps_a_fresh_unreleased_on_top() -> None:
    stamped = release.stamp(CHANGELOG, "1.1.0", date(2026, 12, 12))
    assert "## [Unreleased]\n\n## [1.1.0] - 2026-12-12\n\n### Added\n\n- A thing." in stamped
    assert release.unreleased(stamped) == ""
    assert stamped.count("## [1.0.0]") == 1


def test_every_component_starts_on_one_version() -> None:
    """R1: the members and the GUI agree with the root, so a release moves them together."""
    import json
    import tomllib

    root = release.current_version()
    assert {"meeting-agents", "meeting-server", "meeting-service"} <= set(release.workspace_members())
    members = [*release.ROOT.glob("*/pyproject.toml"), *release.ROOT.glob("services/*/pyproject.toml")]
    versions = {
        str(p.relative_to(release.ROOT)): tomllib.loads(p.read_text())["project"]["version"] for p in members
    }
    versions["gui/package.json"] = json.loads((release.GUI / "package.json").read_text())["version"]
    assert versions == dict.fromkeys(versions, root)
