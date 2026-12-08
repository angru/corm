import io
import runpy
import subprocess
import sys
from pathlib import Path
from shutil import copyfile

import pytest

SCRIPT = Path(".github/scripts/sync_readme_example.py")
README = Path("README.md")
EXAMPLE = Path("docs/examples/project.py")
START = b"<!-- BEGIN PROJECT EXAMPLE -->\n"
END = b"<!-- END PROJECT EXAMPLE -->\n"


@pytest.fixture
def example_checkout(tmp_path):
    root = Path(__file__).resolve().parents[2]
    for path in (SCRIPT, README, EXAMPLE):
        destination = tmp_path / path
        destination.parent.mkdir(parents=True, exist_ok=True)
        copyfile(root / path, destination)
    return tmp_path


def run_sync(checkout, *args):
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        cwd=checkout,
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )


def test_check_accepts_current_example(example_checkout):
    readme = example_checkout / README
    original = readme.read_bytes()

    result = run_sync(example_checkout, "--check")

    assert result.returncode == 0, result.stderr
    assert readme.read_bytes() == original


def test_check_rejects_stale_example_without_writing(example_checkout):
    readme = example_checkout / README
    original = readme.read_bytes()
    (example_checkout / EXAMPLE).write_bytes(b'print("Updated example")\n')

    result = run_sync(example_checkout, "--check")

    assert result.returncode != 0
    assert "README.md example is out of sync" in result.stderr
    assert readme.read_bytes() == original


@pytest.mark.parametrize(
    ("start", "end"),
    [
        pytest.param(b"", END, id="missing"),
        pytest.param(START + START, END, id="duplicated"),
        pytest.param(END, START, id="reordered"),
        pytest.param(b"Ordinary text " + START, END, id="inline-start"),
    ],
)
def test_sync_rejects_invalid_markers_without_writing(example_checkout, start, end):
    readme = example_checkout / README
    before, original_start, rest = readme.read_bytes().partition(START)
    block, original_end, after = rest.partition(END)
    assert original_start and original_end
    damaged = before + start + block + end + after
    readme.write_bytes(damaged)

    result = run_sync(example_checkout)

    assert result.returncode != 0
    assert "README.md must have one pair of project example markers." in result.stderr
    assert readme.read_bytes() == damaged


@pytest.mark.parametrize(
    "newline",
    [pytest.param(b"\n", id="lf"), pytest.param(b"\r\n", id="crlf")],
)
@pytest.mark.parametrize(
    ("code", "fence"),
    [
        pytest.param(b'print("Updated example")\n', b"```", id="plain"),
        pytest.param(b'text = """\n```\n"""\n', b"````", id="backticks"),
    ],
)
def test_sync_updates_only_example_block(example_checkout, newline, code, fence):
    readme = example_checkout / README
    original = readme.read_bytes().replace(b"\r\n", b"\n")
    readme.write_bytes(original.replace(b"\n", newline))
    before, start, rest = original.partition(START)
    _, end, after = rest.partition(END)
    assert start and end
    (example_checkout / EXAMPLE).write_bytes(code)
    expected = before + start + b"\n%spython\n%s%s\n\n" % (fence, code, fence)
    expected += end + after
    expected = expected.replace(b"\n", newline)

    result = run_sync(example_checkout)

    assert result.returncode == 0, result.stderr
    assert readme.read_bytes() == expected

    result = run_sync(example_checkout, "--check")

    assert result.returncode == 0, result.stderr
    assert readme.read_bytes() == expected


def test_sync_normalizes_windows_text_output(example_checkout, monkeypatch):
    readme = example_checkout / README
    before = b"# Example\n\n" + START.replace(b"\n", b"\r\n")
    after = END.replace(b"\n", b"\r\n") + b"\nMore text\n"
    readme.write_bytes(before + b"Stale example\r\n" + after)

    buffer = io.BytesIO()
    with io.TextIOWrapper(buffer, encoding="utf-8", newline="\r\n") as stream:
        stream.write('print("Updated example")\nprint("Second line")\n')
        stream.flush()
        windows_source = buffer.getvalue()
    (example_checkout / EXAMPLE).write_bytes(windows_source)

    # Emulate a text source that retains Windows line endings.
    monkeypatch.setattr(
        Path, "read_text", lambda self, **kwargs: self.read_bytes().decode("utf-8")
    )
    script = example_checkout / SCRIPT
    monkeypatch.setattr(sys, "argv", [str(script)])
    runpy.run_path(str(script), run_name="__main__")

    expected = before + b"\r\n```python\r\n" + windows_source + b"```\r\n\r\n" + after
    assert b"\r\r\n" not in readme.read_bytes()
    assert readme.read_bytes() == expected

    monkeypatch.setattr(sys, "argv", [str(script), "--check"])
    runpy.run_path(str(script), run_name="__main__")
    assert readme.read_bytes() == expected
