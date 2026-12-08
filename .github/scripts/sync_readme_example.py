import argparse
import re
from pathlib import Path

START = re.compile(rb"^<!-- BEGIN PROJECT EXAMPLE -->(?:\r?\n|\Z)", re.MULTILINE)
END = re.compile(rb"^<!-- END PROJECT EXAMPLE -->(?:\r?\n|\Z)", re.MULTILINE)


def main() -> None:
    parser = argparse.ArgumentParser(description="Synchronize the README example.")
    parser.add_argument("--check", action="store_true", help="Check without writing.")
    args = parser.parse_args()

    root = Path(__file__).resolve().parents[2]
    readme = root / "README.md"
    example = root / "docs/examples/project.py"
    original = readme.read_bytes()

    starts = list(START.finditer(original))
    ends = list(END.finditer(original))
    if len(starts) != 1 or len(ends) != 1 or starts[0].end() > ends[0].start():
        raise SystemExit("README.md must have one pair of project example markers.")

    code = example.read_bytes().decode("utf-8")
    code = code.replace("\r\n", "\n").replace("\r", "\n").rstrip("\n")
    longest_run = max(map(len, re.findall(r"`+", code)), default=0)
    fence = "`" * max(3, longest_run + 1)
    start, end = starts[0], ends[0]
    block = f"\n{fence}python\n{code}\n{fence}\n\n".encode()
    if start.group().endswith(b"\r\n"):
        block = block.replace(b"\n", b"\r\n")
    rendered = original[: start.end()] + block + original[end.start() :]
    if rendered == original:
        return
    if args.check:
        raise SystemExit(
            "README.md example is out of sync. Run "
            "uv run python .github/scripts/sync_readme_example.py."
        )
    readme.write_bytes(rendered)


if __name__ == "__main__":
    main()
