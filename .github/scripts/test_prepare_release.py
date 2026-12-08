import pytest
from prepare_release import release_notes


@pytest.fixture
def release_checkout(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "pyproject.toml").write_text('[project]\nversion = "0.0.4"\n')
    return tmp_path


@pytest.mark.parametrize(
    "subheading", ["# Heading", "### Fixed", "   ######\tFixed ###"]
)
@pytest.mark.parametrize("indent", ["", " ", "  ", "   "])
def test_extracts_only_matching_changelog_section(release_checkout, subheading, indent):
    (release_checkout / "CHANGELOG.md").write_text(
        "# Changelog\n\n"
        "## Unreleased\n\nFuture changes\n\n"
        "## 0.0.40\n\nDifferent release\n\n"
        f"{indent}## 0.0.4\n\n{subheading}\n\n- A bug.\n\n"
        "## 0.0.3\n\nOlder release\n"
    )

    assert release_notes("v0.0.4") == f"{subheading}\n\n- A bug."


@pytest.mark.parametrize("closing", [" ##", "\t### \t"])
def test_accepts_closing_hashes_in_release_heading(release_checkout, closing):
    notes = "  - Keep ## here.  \n\n### Fixed ###\n\n- A bug."
    (release_checkout / "CHANGELOG.md").write_text(f"## 0.0.4{closing}\n\n{notes}\n")

    assert release_notes("v0.0.4") == notes


@pytest.mark.parametrize(
    "first_notes, second_notes",
    [("- A bug.\n", ""), ("", "- A bug.\n")],
)
def test_rejects_duplicate_release_headings(
    release_checkout, first_notes, second_notes
):
    (release_checkout / "CHANGELOG.md").write_text(
        f"## 0.0.4\n\n{first_notes}\n## 0.0.4 ##\n\n{second_notes}"
    )

    with pytest.raises(SystemExit, match=r"duplicate '## 0\.0\.4' sections"):
        release_notes("v0.0.4")


@pytest.mark.parametrize("marker, other", [("`", "~"), ("~", "`")])
def test_preserves_fenced_code_in_release_notes(release_checkout, marker, other):
    notes = (
        f"  {marker * 4}markdown\n"
        f"{marker * 3}\n"
        f"{other * 4}\n"
        f"{marker * 4} still in the block\n"
        "<!--\n"
        "   ## example\n"
        f"  {marker * 5} \t\n\n"
        "More release notes."
    )
    (release_checkout / "CHANGELOG.md").write_text(
        f"# Changelog\n\n## 0.0.4\n\n{notes}\n\n## 0.0.3\n\nOlder release\n"
    )

    assert release_notes("v0.0.4") == notes


def test_preserves_html_comments_in_release_notes(release_checkout):
    notes = (
        "<!-- A comment -->\n  <!--\n   ## example\n```\n  -->\n\n  More release notes."
    )
    (release_checkout / "CHANGELOG.md").write_text(
        f"# Changelog\n\n## 0.0.4\n\n{notes}\n\n## 0.0.3\n\nOlder release\n"
    )

    assert release_notes("v0.0.4") == notes


@pytest.mark.parametrize(
    "example", ["`<!--`", "`` `<!--` ``", "``first line\n<!--\nlast line``"]
)
def test_preserves_inline_code_in_release_notes(release_checkout, example):
    notes = f"<!-- A comment -->\n\n- Example: {example}  "
    (release_checkout / "CHANGELOG.md").write_text(
        f"## 0.0.4\n\n{notes}\n\n## 0.0.3\n\nOlder release\n"
    )

    assert release_notes("v0.0.4") == notes


def test_unmatched_backtick_does_not_hide_html_comment(release_checkout):
    notes = "- Unmatched `\n<!--\n## Hidden heading\n-->\n- More notes"
    (release_checkout / "CHANGELOG.md").write_text(
        f"## 0.0.4\n\n{notes}\n## 0.0.3\n\n- A ` in the old release\n"
    )

    assert release_notes("v0.0.4") == notes


def test_escaped_backtick_does_not_hide_html_comment(release_checkout):
    notes = (
        "- Escaped \\`\n<!--\nA plain ` in the comment\n## 0.0.3\n-->\n- More notes"
    )
    (release_checkout / "CHANGELOG.md").write_text(
        f"## 0.0.4\n\n{notes}\n\n## 0.0.3\n\nOlder release\n"
    )

    assert release_notes("v0.0.4") == notes


@pytest.mark.parametrize("body", ["<!--", "# Heading", "### Example"])
def test_accepts_text_inside_a_fenced_block(release_checkout, body):
    notes = f"  ```markdown\n  {body}\n  ```"
    (release_checkout / "CHANGELOG.md").write_text(f"## 0.0.4\n\n{notes}\n")

    assert release_notes("v0.0.4") == notes


def test_rejects_a_mismatched_tag_before_reading_changelog(release_checkout):
    with pytest.raises(SystemExit, match=r"Release tag 'v0\.0\.5' must match v0\.0\.4"):
        release_notes("v0.0.5")


@pytest.mark.parametrize("fence", ["```", "~~~"])
@pytest.mark.parametrize("body", ["", "  \n\t \n"])
def test_rejects_fenced_code_without_text(release_checkout, fence, body):
    (release_checkout / "CHANGELOG.md").write_text(
        f"## 0.0.4\n\n  {fence}python\n{body}  {fence}\n"
    )

    with pytest.raises(SystemExit, match=r"nonempty '## 0\.0\.4' section"):
        release_notes("v0.0.4")


@pytest.mark.parametrize(
    "heading",
    [
        "## 0.0.40\n\nDifferent release",
        "## 0.0.4##\n\nRelease notes",
        "## 0.0.4\n\n",
        "## 0.0.4\n\n   ## 0.0.3\n\nOlder release",
        "## 0.0.4\n\n# Heading",
        "## 0.0.4\n\n  <!--\n## Hidden heading\n  -->",
        "## 0.0.4\n\n### Fixed\n #### Added\n  ##### Changed\n   ######\tRemoved",
    ],
)
def test_requires_nonempty_notes_for_the_version(release_checkout, heading):
    (release_checkout / "CHANGELOG.md").write_text(f"# Changelog\n\n{heading}\n")

    with pytest.raises(SystemExit, match=r"nonempty '## 0\.0\.4' section"):
        release_notes("v0.0.4")
