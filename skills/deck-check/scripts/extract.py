"""Step 1. List every number in a deck, and everything in its source files.

  python extract.py deck.pptx --sources sales.xlsx notes.docx --out work/

Writes work/claims.json (for check.py), work/claims.txt and work/sources.txt (to read).
"""
import argparse
import json
import re
import sys

sys.dont_write_bytecode = True  # leave no cache files in the skill folder
from decimal import Decimal
from pathlib import Path

from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE, PP_PLACEHOLDER

from numbers_util import find_numbers
from sources import SourceError, Sources

SKIP = {PP_PLACEHOLDER.SLIDE_NUMBER, PP_PLACEHOLDER.DATE}
A_T = "{http://schemas.openxmlformats.org/drawingml/2006/main}t"


def walk(shapes):
    for sh in shapes:
        if sh.shape_type == MSO_SHAPE_TYPE.GROUP:
            yield from walk(sh.shapes)
        else:
            yield sh


def clean(text):
    return re.sub(r"[\v\n\r\t]", " ", text or "")


def chart_points(chart):
    for plot in chart.plots:
        cats = [str(c) for c in plot.categories]
        for s in plot.series:
            for i, v in enumerate(s.values):
                if v is not None:
                    yield s.name or "series", cats[i] if i < len(cats) else f"point {i + 1}", v


def read_deck(path):
    """Returns (claims, texts, warnings)."""
    claims, texts, warnings = [], [], []

    def add(slide, count, where, text, context=""):
        text = clean(text)
        if not text.strip():
            return
        texts.append({"slide": slide, "where": where, "text": f"{context}: {text}" if context else text})
        for n in find_numbers(text):
            count[0] += 1
            claims.append({"id": f"s{slide}.{count[0]}", "slide": slide, "where": where, "context": context, "text": text, **n})

    for i, slide in enumerate(Presentation(path).slides, 1):
        count = [0]
        if slide._element.get("show") == "0":
            warnings.append(f"Slide {i} is hidden in the deck. Its numbers were still checked.")
        for sh in walk(slide.shapes):
            if sh.is_placeholder and sh.placeholder_format.type in SKIP:
                continue
            if sh.has_text_frame:
                for p in sh.text_frame.paragraphs:
                    add(i, count, "text", p.text)
            elif getattr(sh, "has_table", False) and sh.has_table:
                grid = [[clean(c.text).strip() for c in row.cells] for row in sh.table.rows]
                for r, row in enumerate(grid):
                    for c, cell in enumerate(row):
                        head = [x for x in (row[0] if c else "", grid[0][c] if r else "") if x]
                        add(i, count, "table", cell, " / ".join(head))
            elif getattr(sh, "has_chart", False) and sh.has_chart:
                try:
                    if sh.chart.has_title and sh.chart.chart_title.has_text_frame:
                        add(i, count, "chart title", sh.chart.chart_title.text_frame.text)
                    for series, cat, v in chart_points(sh.chart):
                        raw = format(Decimal(repr(v)).normalize(), "f")
                        d = len(raw.split(".")[1]) if "." in raw else 0
                        count[0] += 1
                        claims.append({
                            "id": f"s{i}.{count[0]}", "slide": i, "where": "chart", "context": f"{series} / {cat}",
                            "text": raw, "raw": raw, "start": 0, "end": len(raw), "value": Decimal(raw),
                            "tol": Decimal(5) * Decimal(10) ** (-d - 1), "mult": Decimal(1), "decimals": d,
                            "kind": "number", "hint": None})
                except Exception as e:  # unusual chart types should not stop the rest
                    warnings.append(f"Slide {i}: a chart could not be read ({type(e).__name__}). Check it by eye.")
            elif sh.shape_type in (MSO_SHAPE_TYPE.PICTURE, MSO_SHAPE_TYPE.LINKED_PICTURE):
                warnings.append(f"Slide {i}: picture '{sh.name}' was not read. Any numbers inside it are unchecked.")
            elif sh.shape_type in (MSO_SHAPE_TYPE.EMBEDDED_OLE_OBJECT, MSO_SHAPE_TYPE.LINKED_OLE_OBJECT):
                warnings.append(f"Slide {i}: embedded object '{sh.name}' was not read. Check it by eye.")
            elif sh.is_placeholder and sh.placeholder_format.type == PP_PLACEHOLDER.PICTURE:
                warnings.append(f"Slide {i}: picture '{sh.name}' was not read. Any numbers inside it are unchecked.")
        for rel in slide.part.rels.values():
            if rel.reltype.endswith("/diagramData"):
                from lxml import etree
                root = etree.fromstring(rel.target_part.blob, etree.XMLParser(resolve_entities=False))
                for p in root.iter(A_T.replace("}t", "}p")):
                    add(i, count, "SmartArt", "".join(t.text or "" for t in p.iter(A_T)))
        if slide.has_notes_slide and slide.notes_slide.notes_text_frame:
            for p in slide.notes_slide.notes_text_frame.paragraphs:
                add(i, count, "speaker notes", p.text)
    return claims, texts, warnings


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("deck")
    ap.add_argument("--sources", nargs="+", required=True)
    ap.add_argument("--out", default="deck-check-work")
    a = ap.parse_args()
    try:
        if Path(a.deck).suffix.lower() != ".pptx":
            raise SourceError(f"{a.deck}: save the deck as .pptx first")
        src = Sources(a.sources)
        claims, texts, warnings = read_deck(a.deck)
    except SourceError as e:
        sys.exit(f"Cannot start: {e}")
    except Exception as e:
        sys.exit(f"Cannot open a file ({type(e).__name__}: {e}). Is it password-protected, damaged or missing?")
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    data = {"deck": str(Path(a.deck).resolve()), "sources": [str(Path(p).resolve()) for p in a.sources],
            "claims": claims, "warnings": warnings}
    (out / "claims.json").write_text(json.dumps(data, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    lines, slide = [], None
    for t in texts:
        if t["slide"] != slide:
            slide = t["slide"]
            lines.append(f"--- Slide {slide}: all text ---")
        lines.append(f"[{t['where']}] {t['text']}")
    lines.append("\n=== NUMBERS TO MATCH (id | where | number | value | context) ===")
    for c in claims:
        value = format(c["value"].normalize(), "f")
        ctx = c["context"] or c["text"]
        lines.append(f"{c['id']} | {c['where']} | {c['raw']} | {value}{' ' + c['kind'] if c['kind'] != 'number' else ''}"
                     f"{' | ' + c['hint'] if c['hint'] else ''} | {ctx}")
    lines += ["\n=== NOT READ ==="] + warnings if warnings else []
    (out / "claims.txt").write_text("\n".join(lines), encoding="utf-8")
    (out / "sources.txt").write_text(src.dump(), encoding="utf-8")
    print(f"{len(claims)} numbers found in the deck. Read {out / 'claims.txt'} and {out / 'sources.txt'}.")
    for w in warnings:
        print("Note:", w)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
