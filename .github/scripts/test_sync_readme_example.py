import subprocess
import sys
from pathlib import Path
from shutil import copyfile

import pytest

SCRIPT = Path(".github/scripts/sync_readme_example.py")
README = Path("README.md")
EXAMPLE = Path("docs/examples/project.py")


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


def test_sync_updates_only_example_block(example_checkout):
    readme = example_checkout / README
    before, start, rest = readme.read_bytes().partition(
        b"<!-- BEGIN PROJECT EXAMPLE -->\n"
    )
    _, end, after = rest.partition(b"<!-- END PROJECT EXAMPLE -->\n")
    assert start and end
    code = b'print("Updated example")\n'
    (example_checkout / EXAMPLE).write_bytes(code)
    expected = before + start + b"\n```python\n" + code + b"```\n\n" + end + after

    result = run_sync(example_checkout)

    assert result.returncode == 0, result.stderr
    assert readme.read_bytes() == expected

    result = run_sync(example_checkout, "--check")

    assert result.returncode == 0, result.stderr
    assert readme.read_bytes() == expected
