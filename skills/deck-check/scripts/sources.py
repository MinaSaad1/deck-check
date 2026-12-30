"""Read source files (.xlsx, .xlsm, .csv, .docx).

A source value has an address:
  sales.xlsx|Sheet1|B5        one cell
  sales.xlsx|Sheet1|B2:B9     a range
  notes.docx|P12#1            first number in paragraph 12
  notes.docx|T1R2C3#1         first number in table 1, row 2, column 3
  data.csv|B5                 a csv cell, addressed like a sheet
"""
import csv
import datetime as dt
import re
from pathlib import Path

from openpyxl import load_workbook
from openpyxl.utils import get_column_letter, range_boundaries

from numbers_util import find_numbers


class SourceError(Exception):
    pass


class Sheet:
    def __init__(self, cells, formulas=None, hidden=False, percent=()):
        self.cells, self.formulas = cells, formulas or {}
        self.hidden, self.percent = hidden, set(percent)
        self.max_row = max((r for r, _ in cells), default=0)
        self.max_col = max((c for _, c in cells), default=0)

    def label(self, row, col):
        """Nearest text to the left and above, so a reader can judge the match."""
        text = lambda v: isinstance(v, str) and v.strip() and not find_numbers_only(v)
        left = next((self.cells[row, c] for c in range(col - 1, 0, -1) if text(self.cells.get((row, c)))), None)
        above = [self.cells[r, col] for r in range(row - 1, 0, -1) if (r, col) in self.cells]
        top = next((v for v in above if text(v)), None)
        if top is None and above and isinstance(above[-1], int) and 1900 <= above[-1] <= 2100:
            top = above[-1]  # a year heading: only the first cell in the column, never a value below it
        return " / ".join(str(x).strip() for x in (left, top) if x is not None)


def find_numbers_only(v):
    n = find_numbers(v)
    return len(n) == 1 and n[0]["raw"] == v.strip()


def _load_xlsx(path):
    values = load_workbook(path, data_only=True)
    formulas = load_workbook(path, data_only=False)
    sheets = {}
    for ws in values.worksheets:
        cells, forms, pct = {}, {}, []
        for row in ws.iter_rows():
            for c in row:
                if c.value is not None:
                    cells[c.row, c.column] = c.value
                    if "%" in (c.number_format or ""):
                        pct.append((c.row, c.column))
        for row in formulas[ws.title].iter_rows():
            for c in row:
                if c.data_type == "f":
                    forms[c.row, c.column] = str(getattr(c.value, "text", c.value))
        for k in forms:
            cells.setdefault(k, None)
        sheets[ws.title] = Sheet(cells, forms, ws.sheet_state != "visible", pct)
    return sheets


def _load_csv(path):
    for enc in ("utf-8-sig", "cp1256"):
        try:
            text = path.read_text(encoding=enc)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise SourceError(f"{path.name}: cannot read this file's text encoding")
    try:
        dialect = csv.Sniffer().sniff(text[:4096], ",;\t|")
    except csv.Error:
        dialect = csv.excel
    cells, pct = {}, []
    for r, row in enumerate(csv.reader(text.splitlines(), dialect), 1):
        for c, v in enumerate(row, 1):
            if not v.strip():
                continue
            n = find_numbers(v)
            if len(n) == 1 and n[0]["raw"] == v.strip().lstrip("-−").strip("()") and n[0]["hint"] != "date or time":
                cells[r, c] = float(n[0]["value"])
                if n[0]["kind"] == "percent":
                    pct.append((r, c))
            else:
                cells[r, c] = v
    return {"": Sheet(cells, percent=pct)}


def _load_docx(path):
    import docx
    doc = docx.Document(path)
    blocks = {f"P{i}": p.text for i, p in enumerate(doc.paragraphs, 1) if p.text.strip()}
    for t, table in enumerate(doc.tables, 1):
        for r, row in enumerate(table.rows, 1):
            for c, cell in enumerate(row.cells, 1):
                if cell.text.strip():
                    blocks[f"T{t}R{r}C{c}"] = cell.text
    return blocks


class Sources:
    def __init__(self, paths):
        self.books, self.docs = {}, {}
        for p in map(Path, paths):
            if p.name in self.books or p.name in self.docs:
                raise SourceError(f"two source files are both called {p.name}; rename one")
            ext = p.suffix.lower()
            if ext in (".xlsx", ".xlsm"):
                self.books[p.name] = _load_xlsx(p)
            elif ext == ".csv":
                self.books[p.name] = _load_csv(p)
            elif ext == ".docx":
                self.docs[p.name] = _load_docx(p)
            else:
                raise SourceError(f"{p.name}: use .xlsx, .xlsm, .csv or .docx (save older formats as one of these first)")

    def get(self, ref):
        """Returns {values: [...], single: bool, label, address}. Raises SourceError."""
        name, _, rest = ref.partition("|")
        sheet_name, bar, area = rest.rpartition("|")  # a sheet name may itself contain |
        parts = [name.strip()] + ([sheet_name.strip()] if bar else []) + [area.strip()]
        name = parts[0]
        if name in self.docs:
            return self._doc(name, parts, ref)
        if name not in self.books:
            raise SourceError(f"{ref}: no source file called {name}")
        book = self.books[name]
        if len(parts) == 2 and "" in book:
            parts = [name, "", parts[1]]
        if len(parts) != 3 or parts[1] not in book:
            raise SourceError(f"{ref}: write it as file|sheet|cell. Sheets: {', '.join(book) or '(csv)'}")
        sheet, area = book[parts[1]], parts[2].replace("$", "").upper()
        if not re.fullmatch(r"[A-Z]{1,3}\d+(:[A-Z]{1,3}\d+)?", area):
            raise SourceError(f"{ref}: '{parts[2]}' is not a cell or range")
        c1, r1, c2, r2 = range_boundaries(area)
        single = ":" not in area
        values, cells = [], []
        for r in range(min(r1, r2), max(r1, r2) + 1):
            for c in range(min(c1, c2), max(c1, c2) + 1):
                v, where = sheet.cells.get((r, c)), f"{get_column_letter(c)}{r}"
                if v is None and (r, c) in sheet.formulas:
                    raise SourceError(f"{ref}: {where} is a formula with no saved result. Open the file in Excel, save it, and run again")
                if isinstance(v, str) and v.startswith("#"):
                    raise SourceError(f"{ref}: {where} contains the Excel error {v}")
                if isinstance(v, str) and find_numbers_only(v):
                    v = float(find_numbers(v)[0]["value"])
                if isinstance(v, bool) or not isinstance(v, (int, float)):
                    if single:
                        raise SourceError(f"{ref}: {'is empty' if v is None else f'holds text or a date, not a number: {v!r}'}")
                    continue
                values.append(float(v))
                cells.append((f"{name}|{parts[1]}|{where}" if parts[1] else f"{name}|{where}", sheet.label(r, c)))
        if not values:
            raise SourceError(f"{ref}: no numbers in this range")
        label = sheet.label(r1, c1) if single else f"{sheet.label(r1, c1)} … {sheet.label(r2, c2)}"
        return {"values": values, "single": single, "label": label, "hidden": sheet.hidden, "cells": cells}

    def _doc(self, name, parts, ref):
        m = re.fullmatch(r"(P\d+|T\d+R\d+C\d+)(?:#(\d+))?", parts[-1].upper())
        if len(parts) != 2 or not m or m[1] not in self.docs[name]:
            raise SourceError(f"{ref}: write it as {name}|P12#1 or {name}|T1R2C3#1, using an address from sources.txt")
        text, i = self.docs[name][m[1]], int(m[2] or 1)
        nums = find_numbers(text)
        if not 1 <= i <= len(nums):
            raise SourceError(f"{ref}: that text has {len(nums)} number(s)")
        n = nums[i - 1]
        a, b = max(0, n["start"] - 60), n["end"] + 60
        label = ("…" if a else "") + text[a:b].strip() + ("…" if b < len(text) else "")
        t = re.fullmatch(r"T(\d+)R(\d+)C(\d+)", m[1])
        if t:  # a bare table cell says nothing without its row and column headings
            heads = [self.docs[name].get(k) for k in (f"T{t[1]}R{t[2]}C1", f"T{t[1]}R1C{t[3]}") if k != m[1]]
            label = " / ".join(h.strip() for h in heads if h) or label
        return {"values": [float(n["value"])], "single": True, "label": label, "hidden": False, "cells": [(ref, label)]}

    def dump(self):
        """Readable, greppable listing of everything in the sources."""
        out = []
        for name, blocks in self.docs.items():
            out.append(f"=== {name} (Word) ===")
            for k, text in blocks.items():
                nums = [f"#{i}={n['raw']}" for i, n in enumerate(find_numbers(text), 1)]
                out.append(f"{name}|{k}: {' '.join(text.split())}" + (f"   [{', '.join(nums)}]" if nums else ""))
        for name, book in self.books.items():
            for title, sh in book.items():
                out.append(f"=== {name}|{title}{' (HIDDEN SHEET)' if sh.hidden else ''} ===")
                rows = {}
                for (r, c), v in sorted(sh.cells.items()):
                    if isinstance(v, (dt.datetime, dt.date)):
                        v = v.isoformat()[:10]
                    elif isinstance(v, float) and v.is_integer():
                        v = int(v)
                    f = sh.formulas.get((r, c))
                    note = f" {{{f}}}" if f else ""
                    note += " (%)" if (r, c) in sh.percent else ""
                    rows.setdefault(r, []).append(f"{get_column_letter(c)}{r}={'NO SAVED VALUE' if v is None else v}{note}")
                out += [" | ".join(v) for v in rows.values()]
        return "\n".join(out)
