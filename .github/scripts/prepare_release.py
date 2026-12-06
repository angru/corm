import re
import sys
import tomllib
from collections.abc import Iterator
from pathlib import Path


def changelog_sections(changelog: str) -> Iterator[str]:
    fence = ""
    start = None
    for match in re.finditer(
        r"^## |^ {0,3}(`{3,}|~{3,})([^\n]*)", changelog, re.MULTILINE
    ):
        marker, suffix = match.groups()
        if fence:
            if marker and marker.startswith(fence) and not suffix.strip(" \t"):
                fence = ""
        elif marker:
            if marker[0] == "~" or "`" not in suffix:
                fence = marker
        else:
            if start is not None:
                yield changelog[start : match.start()]
            start = match.end()
    if start is not None:
        yield changelog[start:]


def release_notes(tag: str) -> str:
    with Path("pyproject.toml").open("rb") as project_file:
        version = tomllib.load(project_file)["project"]["version"]
    if tag != f"v{version}":
        raise SystemExit(
            f"Release tag {tag!r} must match v{version} in pyproject.toml."
        )

    changelog = Path("CHANGELOG.md").read_text(encoding="utf-8")
    for section in changelog_sections(changelog):
        heading, _, notes = section.partition("\n")
        if heading.strip() == version and notes.strip():
            return notes.strip("\n")

    raise SystemExit(f"CHANGELOG.md must have a nonempty '## {version}' section.")


if __name__ == "__main__":
    print(release_notes(sys.argv[1]))
