import sys
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).parents[1] / "skills/deck-check/scripts"))
from numbers_util import find_numbers  # noqa: E402

CASES = {
    # currency and scale
    "Sales hit $4.2M": [4200000], "EGP4.2M and EGP 1,250": [4200000, 1250], "US$ 3.5 billion": [3.5e9],
    "5M": [5e6], "5 M": [5e6], "£1.5bn-£2bn": [1.5e9, 2e9], "CHF500": [500], "Rs500": [500],
    # percentages are fractions
    "up 12.5%": [.125], "3 pp": [.03], "up 3.5 percentage points": [.035], "up 6 points": [6], "25 bps": [.0025], "~40%": [.4], "100%": [1],
    # signs and ranges
    "-8% vs +3%": [-.08, .03], "–8%": [-.08], "Growth: -3.2%": [-.032], "(1,234)": [-1234], "+20": [20],
    "10-15%": [.10, .15], "10–15%": [.10, .15], "4 to 5 million": [4e6, 5e6], "Sales 2026 - 5 stores": [2026, 5],
    # separators
    "1.234.567": [1234567], "1.234,56": [1234.56], "4,2 million": [4.2e6], "1\u00a0234\u00a0567": [1234567],
    # Arabic
    "٤٫٢ مليون": [4.2e6], "نمو ١٢٪": [.12],
    # labels are not figures, but anything unclear is kept
    "Q3 FY26 H1 B2B A4": [], "v2.1.3": [], "COVID-19": [19], "Top-10 list": [10], "Phase-2": [2],
    # words that only look like units
    "5 months, 3 more, 2 bags, 7 key": [5, 3, 2, 7], "5 m wide": [5], "24h and 1st": [24, 1], "x3 faster": [3],
    "": [], "no digits": [], "0": [0],
}


class Numbers(unittest.TestCase):
    def test_values(self):
        for text, want in CASES.items():
            with self.subTest(text):
                got = [float(n["value"]) for n in find_numbers(text)]
                self.assertEqual(len(got), len(want), got)
                for a, b in zip(got, want):
                    self.assertAlmostEqual(a, b, delta=1e-9 * max(1, abs(b)))


if __name__ == "__main__":
    unittest.main()
