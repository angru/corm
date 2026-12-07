import re
import sys
import tomllib
from collections.abc import Iterator
from pathlib import Path


def changelog_sections(changelog: str) -> Iterator[str]:
    fence = ""
    in_comment = False
    start = None
    for line in re.finditer(r"^[^\n]+", changelog, re.MULTILINE):
        content = line.group()
        if not in_comment:
            fence_match = re.match(r" {0,3}(`{3,}|~{3,})(.*)", content)
            if fence:
                if fence_match:
                    marker, suffix = fence_match.groups()
                    if marker.startswith(fence) and not suffix.strip(" \t"):
                        fence = ""
                continue
            if fence_match:
                marker, suffix = fence_match.groups()
                if marker[0] == "~" or "`" not in suffix:
                    fence = marker
                    continue
            if content.startswith("## "):
                if start is not None:
                    yield changelog[start : line.start()]
                start = line.start() + len("## ")
        for delimiter in re.findall(r"<!--|-->", content):
            if in_comment:
                in_comment = delimiter != "-->"
            else:
                in_comment = delimiter == "<!--"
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
