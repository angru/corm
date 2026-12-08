import re
import sys
import tomllib
from collections.abc import Iterator
from pathlib import Path


# Match complete code spans before scanning their contents for comments.
INLINE_TOKEN = re.compile(
    r"<!--|(?P<ticks>`+)(?!`).*?(?<!`)(?P=ticks)(?!`)|`+|[^`<]+|<"
)


def changelog_sections(changelog: str) -> Iterator[tuple[str, bool]]:
    fence = ""
    in_comment = False
    start = None
    has_notes = False
    for line in re.finditer(r"^[^\n]+", changelog, re.MULTILINE):
        content = line.group()
        is_heading = False
        if not in_comment:
            fence_match = re.match(r" {0,3}(`{3,}|~{3,})(.*)", content)
            if fence:
                if fence_match:
                    marker, suffix = fence_match.groups()
                    if marker.startswith(fence) and not suffix.strip(" \t"):
                        fence = ""
                        continue
                if content.strip():
                    has_notes = True
                continue
            if fence_match:
                marker, suffix = fence_match.groups()
                if marker[0] == "~" or "`" not in suffix:
                    fence = marker
                    continue
            heading_match = re.match(r" {0,3}##(?:[ \t]|$)", content)
            if heading_match:
                if start is not None:
                    yield changelog[start : line.start()], has_notes
                start = line.start() + heading_match.end()
                has_notes = False
                is_heading = True
            elif re.match(r" {0,3}(?:#|#{3,6})(?:[ \t]|$)", content):
                is_heading = True
        position = 0
        while position < len(content):
            if in_comment:
                end = content.find("-->", position)
                if end == -1:
                    break
                in_comment = False
                position = end + 3
            else:
                token = INLINE_TOKEN.match(content, position)
                assert token is not None
                part = token.group()
                in_comment = part == "<!--"
                if not in_comment and not is_heading and part.strip():
                    has_notes = True
                position = token.end()
    if start is not None:
        yield changelog[start:], has_notes


def release_notes(tag: str) -> str:
    with Path("pyproject.toml").open("rb") as project_file:
        version = tomllib.load(project_file)["project"]["version"]
    if tag != f"v{version}":
        raise SystemExit(
            f"Release tag {tag!r} must match v{version} in pyproject.toml."
        )

    changelog = Path("CHANGELOG.md").read_text(encoding="utf-8")
    for section, has_notes in changelog_sections(changelog):
        heading, _, notes = section.partition("\n")
        heading = re.sub(r"[ \t]+#+[ \t]*$", "", heading)
        if heading.strip() == version and has_notes:
            return notes.strip("\n")

    raise SystemExit(f"CHANGELOG.md must have a nonempty '## {version}' section.")


if __name__ == "__main__":
    print(release_notes(sys.argv[1]))
