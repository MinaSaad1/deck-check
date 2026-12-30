"""Runs the real scripts on real files, including awkward and hostile ones."""
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from openpyxl import Workbook
from pptx import Presentation
from pptx.util import Inches

ROOT = Path(__file__).parents[1]
SCRIPTS = ROOT / "skills/deck-check/scripts"
DEMO = ROOT / "demo"
sys.dont_write_bytecode = True
sys.path.insert(0, str(SCRIPTS))
import check  # noqa: E402
import extract  # noqa: E402


def run(script, *args, cwd):
    """Same as the command line, without starting Python again each time."""
    out, code, before = io.StringIO(), 0, os.getcwd()
    os.chdir(cwd)
    try:
        with mock.patch.object(sys, "argv", [script, *map(str, args)]), contextlib.redirect_stdout(out):
            {"check.py": check, "extract.py": extract}[script].main()
    except SystemExit as e:
        code = 1
        out.write(str(e.code))
    finally:
        os.chdir(before)
    return code, out.getvalue()


def run_command(script, *args, cwd):
    r = subprocess.run([sys.executable, "-B", str(SCRIPTS / script), *map(str, args)],
                       capture_output=True, text=True, encoding="utf-8", cwd=cwd)
    return r.returncode, r.stdout + r.stderr


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = Path(tempfile.mkdtemp())
        cls.addClassCleanup(shutil.rmtree, cls.dir, ignore_errors=True)

    def expect(self, result, ok, text):
        code, out = result
        self.assertNotIn("Traceback", out)
        self.assertEqual(code == 0, ok, out)
        self.assertIn(text, out)


class Demo(Base):
    def test_finds_every_planted_error(self):
        self.expect(run_command("extract.py", DEMO / "sunbird-q3-review.pptx", "--sources", DEMO / "sunbird-sales.xlsx",
                        DEMO / "customer-survey.docx", "--out", "w", cwd=self.dir), True, "40 numbers")
        shutil.copy(ROOT / "tests/demo-matches.json", self.dir / "w/matches.json")
        code, out = run_command("check.py", "w", cwd=self.dir)
        self.assertEqual(code, 0, out)
        self.assertIn("5 wrong, 2 no source, 32 match", out)
        for wrong in ("WRONG s3.1", "WRONG s3.6", "WRONG s4.7", "WRONG s5.2", "FALSE (slide 2)"):
            self.assertIn(wrong, out)


class DeckLayouts(Base):
    def test_smartart_charts_notes_and_merged_cells(self):
        from pptx.chart.data import CategoryChartData, XyChartData
        from pptx.enum.chart import XL_CHART_TYPE
        from pptx.opc.package import Part
        from pptx.opc.packuri import PackURI
        p = Presentation()
        s = p.slides.add_slide(p.slide_layouts[6])
        xml = ('<dgm:dataModel xmlns:dgm="http://schemas.openxmlformats.org/drawingml/2006/diagram" '
               'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"><dgm:ptLst><dgm:pt><dgm:t><a:p>'
               '<a:r><a:t>Reach 7</a:t></a:r><a:r><a:t>5%</a:t></a:r></a:p></dgm:t></dgm:pt></dgm:ptLst></dgm:dataModel>')
        part = Part(PackURI("/ppt/diagrams/data1.xml"), "application/vnd.openxmlformats-officedocument.drawingml.diagramData+xml",
                    p.part.package, xml.encode())
        s.part.relate_to(part, "http://schemas.openxmlformats.org/officeDocument/2006/relationships/diagramData")
        pie = CategoryChartData()
        pie.categories = ["A", "B"]
        pie.add_series("Share", (0.61, None))
        s.shapes.add_chart(XL_CHART_TYPE.PIE, 0, 0, Inches(3), Inches(3), pie)
        xy = XyChartData()
        xy.add_series("Points").add_data_point(3, 8.5)
        s.shapes.add_chart(XL_CHART_TYPE.XY_SCATTER, 0, 0, Inches(3), Inches(3), xy)
        t = s.shapes.add_table(2, 2, 0, 0, Inches(4), Inches(2)).table
        t.cell(0, 0).merge(t.cell(0, 1))
        t.cell(0, 0).text, t.cell(1, 1).text = "Totals", "1,900"
        run_ = s.shapes.add_textbox(0, 0, Inches(3), Inches(1)).text_frame.paragraphs[0]
        for piece in ("Split 4", ".2", "M"):
            run_.add_run().text = piece
        s.notes_slide.notes_text_frame.text = "Say 33 here"
        p.save(self.dir / "l.pptx")
        (self.dir / "s.csv").write_text("a,1\n")
        self.expect(run("extract.py", "l.pptx", "--sources", "s.csv", "--out", "l", cwd=self.dir), True, "numbers found")
        claims = json.loads((self.dir / "l/claims.json").read_text(encoding="utf-8"))["claims"]
        got = sorted((c["where"], float(c["value"])) for c in claims)
        self.assertEqual(got, sorted([("SmartArt", .75), ("chart", .61), ("chart", 8.5), ("table", 1900), ("text", 4.2e6), ("speaker notes", 33)]))


class Inputs(Base):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        d = cls.dir
        wb = Workbook()
        ws = wb.active
        ws.title = "It's | odd"
        ws.append(["مصر", 10, None, "n/a", "#REF!", "12%"])
        ws["C1"] = "=B1*2"
        hidden = wb.create_sheet("Hidden")
        hidden["A1"] = 5
        hidden.sheet_state = "hidden"
        z = wb.create_sheet("Z")
        z["A1"], z["B1"], z["C1"] = 0, 42, 1000000
        label = wb.create_sheet("Label")
        for row in (["Item", "Aug"], ["Tea", 1988], ["Mint", 42]):
            label.append(row)
        block = wb.create_sheet("Block")
        block.append([42, 1])
        block.append([1000000, 5])
        wb.save(d / "s.xlsx")
        (d / "d.csv").write_text("Region;Sales\nA;1,5\nB;(20)\nC;30%\n", encoding="utf-8")
        (d / "junk.xlsx").write_text("not a zip")
        (d / "empty.csv").write_text("")
        p = Presentation()
        s = p.slides.add_slide(p.slide_layouts[6])
        box = s.shapes.add_group_shape().shapes.add_textbox(0, 0, Inches(5), Inches(2))
        box.text_frame.text = "نمو المبيعات ٤٢ <script>alert(1)</script>"
        s.shapes.add_textbox(0, 0, Inches(5), Inches(2)).text_frame.text = 'Cost 1.0M & 5 "x"'
        s2 = p.slides.add_slide(p.slide_layouts[6])
        s2._element.set("show", "0")
        s2.shapes.add_textbox(0, 0, Inches(5), Inches(2)).text_frame.text = "Hidden 5"
        p.save(d / "d.pptx")
        Presentation().save(d / "empty.pptx")
        cls.first = run("extract.py", "d.pptx", "--sources", "s.xlsx", "d.csv", "--out", "w", cwd=d)

    def extract(self, *a):
        return run("extract.py", *a, cwd=self.dir)

    def check(self, matches, statements=()):
        (self.dir / "w/matches.json").write_text(json.dumps({"matches": matches, "statements": list(statements)}), encoding="utf-8")
        return run("check.py", "w", cwd=self.dir)

    REST = [{"ids": ["s1.2", "s1.3", "s1.4", "s2.1"], "status": "not_a_claim", "why": "x"}]

    def one(self, ref, expr="a", **k):
        """Match the deck's 42 to one source reference."""
        return self.check([{"ids": ["s1.1"], "refs": {"a": ref}, "expr": expr, **k}] + self.REST)

    def test_files(self):
        self.expect(self.first, True, "Slide 2 is hidden")
        self.expect(self.extract("no.pptx", "--sources", "s.xlsx"), False, "Cannot open")
        self.expect(self.extract("x.ppt", "--sources", "s.xlsx"), False, "save the deck as .pptx")
        self.expect(self.extract("d.pptx", "--sources", "junk.xlsx"), False, "Cannot open")
        self.expect(self.extract("d.pptx", "--sources", "x.pdf"), False, "use .xlsx")
        self.expect(self.extract("d.pptx", "--sources", "empty.csv", "--out", "e1"), True, "5 numbers")
        self.expect(self.extract("empty.pptx", "--sources", "s.xlsx", "--out", "e2"), True, "0 numbers")
        (self.dir / "e2/matches.json").write_text("{}")
        self.expect(run("check.py", "e2", cwd=self.dir), True, "0 claims checked")

    def test_every_number_needs_one_entry(self):
        skip = lambda i: {"ids": [i], "status": "not_a_claim", "why": "x"}
        self.expect(self.check([skip("s1.1")]), False, "4 numbers have no entry")
        self.expect(self.check([skip("s1.1"), skip("s1.1")] + self.REST), False, "already has a match")
        self.expect(self.check([skip("s9.9")]), False, "unknown number id")
        self.expect(self.check([{"ids": ["s1.1"], "status": "no_source"}] + self.REST), False, "say why")
        self.expect(self.check([{"ids": ["s1.1"]}] + self.REST), False, "needs refs")

    def test_bad_references_are_refused(self):
        for ref, message in {
            "s.xlsx|It's | odd|C1": "no saved result", "s.xlsx|It's | odd|E1": "Excel error", "s.xlsx|Z|D9": "is empty",
            "d.csv|A2": "holds text", "s.xlsx|Nope|B1": "Sheets:", "z.xlsx|Z|B1": "no source file",
        }.items():
            with self.subTest(ref):
                self.expect(self.one(ref), False, message)

    def test_unsafe_or_broken_formulas_are_refused(self):
        for expr, message in {
            "__import__('os').system('echo hi')": "only + - *", "a.__class__": "only + - *", "9**9**9": "only + - *",
            "a +": "cannot read the formula", "1/a": "divides by zero",
        }.items():
            with self.subTest(expr):
                self.expect(self.one("s.xlsx|Z|A1", expr), False, message)

    def test_ranges(self):
        r = "s.xlsx|Z|A1:C1"
        self.expect(self.one(r, "min(a+a)+42"), True, "1 match")
        self.expect(self.one(r, "count(a > 2)+40"), True, "1 match")
        self.expect(self.one(r, "a*2"), False, "Put sum()")
        self.expect(self.one(r, "count(1 < a < 3)"), False, "compare two ranges")
        two = {"a": r, "b": "s.xlsx|Z|A1:B1"}
        self.expect(self.check([{"ids": ["s1.1"], "refs": two, "expr": "sum(a+b)"}] + self.REST), False, "different lengths")
        self.expect(self.check([{"ids": ["s1.1"], "each": r}] + self.REST), False, "1 numbers but 3")
        pair = {"n": "s.xlsx|Z|B1:B1", "o": "s.xlsx|Z|A1:A1"}
        self.expect(self.check([{"ids": ["s1.1"], "each": pair, "expr": "n+o"}] + self.REST), True, "1 match")

    def test_a_block_is_read_row_by_row(self):
        block = {"each": "s.xlsx|Block|A1:B2", "ids": ["s1.1", "s1.2", "s1.3", "s1.4"]}
        rest = [{"ids": ["s2.1"], "status": "not_a_claim", "why": "x"}]
        self.expect(self.check([block] + rest), True, "0 wrong, 0 no source, 4 match")

    def test_values_are_read_correctly(self):
        for ref, expr in {
            "s.xlsx|Z|B1": "a", "s.xlsx|It's | odd|B1": "a+32", "s.xlsx|It's | odd|F1": "a*350", "s.xlsx|Hidden|A1": "a+37",
            "d.csv|B2": "a*28", "d.csv|B3": "a+62", "d.csv|B4": "a*140",
        }.items():
            with self.subTest(ref):
                self.expect(self.one(ref, expr), True, "0 wrong, 0 no source, 1 match")

    def test_wrong_numbers_and_statements(self):
        self.expect(self.one("s.xlsx|Z|B1", "a*100"), True, "about 100x apart")
        false = [{"slide": 1, "text": "<b>x</b>", "refs": {"a": "s.xlsx|Z|A1"}, "expr": "a > 1"}]
        ok = [{"ids": ["s1.1"], "refs": {"a": "s.xlsx|Z|B1"}}] + self.REST
        self.expect(self.check(ok, false), True, "FALSE (slide 1)")
        page = (self.dir / "w/deck-check-report.html").read_text(encoding="utf-8")
        self.assertNotIn("<script>", page)
        self.assertNotIn("<b>x</b>", page)
        self.assertIn("&lt;script&gt;", page)

    def test_a_sales_figure_is_not_mistaken_for_a_year_heading(self):
        self.expect(self.one("s.xlsx|Label|B3"), True, "1 match")
        page = (self.dir / "w/deck-check-report.html").read_text(encoding="utf-8")
        self.assertIn("(Mint / Aug)", page)

    def test_broken_plan(self):
        (self.dir / "w/matches.json").write_text("{bad")
        self.expect(run("check.py", "w", cwd=self.dir), False, "No report written")


if __name__ == "__main__":
    unittest.main()
