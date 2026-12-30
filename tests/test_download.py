import sys
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).parents[1]
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "tools"))
import make_zip  # noqa: E402


class Download(unittest.TestCase):
    def test_zip_matches_the_skill(self):
        with zipfile.ZipFile(make_zip.ZIP) as z:
            packed = {n: z.read(n) for n in z.namelist()}
        self.assertEqual(packed, dict(make_zip.skill_files()), "Run: python tools/make_zip.py")
        self.assertIn("deck-check/SKILL.md", packed)


if __name__ == "__main__":
    unittest.main()
