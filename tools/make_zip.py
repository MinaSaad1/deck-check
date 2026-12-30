"""Builds download/deck-check.zip, the file people upload to the Claude app.

Run it after changing anything in skills/deck-check. The tests fail if you forget.
"""
import zipfile
from pathlib import Path

ROOT = Path(__file__).parents[1]
SKILL = ROOT / "skills/deck-check"
ZIP = ROOT / "download/deck-check.zip"


def skill_files():
    """Archive name and content of each file, with the same line endings on every system."""
    for path in sorted(p for p in SKILL.rglob("*") if p.suffix in (".md", ".py")):
        yield path.relative_to(SKILL.parent).as_posix(), path.read_bytes().replace(b"\r\n", b"\n")


if __name__ == "__main__":
    with zipfile.ZipFile(ZIP, "w", zipfile.ZIP_DEFLATED) as z:
        for name, content in skill_files():
            z.writestr(zipfile.ZipInfo(name, (2026, 1, 1, 0, 0, 0)), content, zipfile.ZIP_DEFLATED)
    print(f"Wrote {ZIP.relative_to(ROOT)}")
