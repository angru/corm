import argparse
import re
import tomllib
from collections.abc import Iterator
from pathlib import Path

# Code spans can cross soft line breaks, but cannot cross Markdown block boundaries.
INLINE_TOKEN = re.compile(
    r"""
    <!--
    | \\[\\`]  # Escaped backslash or backtick outside a code span
    | (?P<ticks>`+)(?!`)
        (?: [^\n] | \n (?!
            [ \t]*(?:\n|$)                              # blank line
            | [ ]{0,3}\#{1,6}(?:[ \t]|\n|$)            # ATX heading
            | [ ]{0,3}(?:~{3,}|`{3,}[^`\n]*(?:\n|$)) # opening fence
        ))*?
        (?<!`)(?P=ticks)(?!`)
    | `+ | [^`<\\\n]+ | [<\\]
    """,
    re.VERBOSE,
)


def changelog_sections(changelog: str) -> Iterator[tuple[str, bool]]:
    fence = ""
    in_comment = False
    start = None
    has_notes = False
    code_end = 0
    for line in re.finditer(r"^[^\n]+", changelog, re.MULTILINE):
        if line.end() <= code_end:
            continue
        content = line.group()
        is_heading = False
        if not in_comment and line.start() >= code_end:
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
        position = max(line.start(), code_end)
        limit = line.end() if is_heading else len(changelog)
        while position < line.end():
            if in_comment:
                end = changelog.find("-->", position, line.end())
                if end == -1:
                    break
                in_comment = False
                position = end + 3
            else:
                token = INLINE_TOKEN.match(changelog, position, limit)
                assert token is not None
                part = token.group()
                in_comment = part == "<!--"
                if not in_comment and not is_heading and part.strip():
                    has_notes = True
                position = token.end()
                if position > line.end():
                    code_end = position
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
    matching_notes = None
    for section, has_notes in changelog_sections(changelog):
        heading, _, notes = section.partition("\n")
        heading = re.sub(r"[ \t]+#+[ \t]*$", "", heading)
        if heading.strip() != version:
            continue
        if matching_notes is not None:
            raise SystemExit(f"CHANGELOG.md has duplicate '## {version}' sections.")
        matching_notes = notes.strip("\n") if has_notes else ""

    if matching_notes:
        return matching_notes

    raise SystemExit(f"CHANGELOG.md must have a nonempty '## {version}' section.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Print notes for a release.")
    parser.add_argument("tag", help="Release tag matching the project version (v0.0.4)")
    print(release_notes(parser.parse_args().tag))
