"""Find numbers in text and turn them into exact values.

Percentages become fractions (12% -> 0.12) and suffixes are applied (4.2M ->
4200000), so a deck figure and a source figure are always on the same footing.
"""
import re
from decimal import Decimal

ARABIC = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹٫٬٪", "01234567890123456789.,%")
CUR = r"(?:US\$|E£|[$€£¥₹]|(?:EGP|USD|EUR|GBP|SAR|AED|QAR|KWD|LE|Rs)(?![A-Za-z]))"
SCALES = {
    "thousand": 10**3, "million": 10**6, "billion": 10**9, "trillion": 10**12,
    "k": 10**3, "m": 10**6, "mn": 10**6, "mm": 10**6, "b": 10**9, "bn": 10**9, "tn": 10**12,
    "ألف": 10**3, "الف": 10**3, "مليون": 10**6, "مليار": 10**9,
}
SUFFIX = (
    r"(?P<suf>\s?%|\s?(?:percentage points?|percent|per cent|pp|pts|bps)(?![A-Za-z])"
    r"|\s?(?:thousand|million|billion|trillion|bn|mn|tn|ألف|الف|مليون|مليار)(?!\w)"
    r"|(?:mm|[kKmMbB])(?![A-Za-z])|\s[KMB](?![A-Za-z]))?"
)
NUM = re.compile(
    r"(?P<cur>" + CUR + r"\s?)?"
    r"(?P<num>\d+(?:[.,\u00a0\u202f]\d+)*)" + SUFFIX
)
DATE = re.compile(r"\b(?:\d{4}-\d{1,2}-\d{1,2}|\d{1,2}/\d{1,2}/\d{2,4}|\d{1,2}:\d{2})\b")


def _plain(raw):
    """Resolve thousands and decimal separators. Returns (Decimal, decimals)."""
    s = re.sub(r"[\u00a0\u202f]", "", raw)
    dot, comma = s.rfind("."), s.rfind(",")
    if dot >= 0 and comma >= 0:
        s = s.replace(",", "") if dot > comma else s.replace(".", "").replace(",", ".")
    elif comma >= 0:
        # 4,200 is thousands; 4,2 is a decimal comma
        s = s.replace(",", "") if re.fullmatch(r"\d{1,3}(,\d{3})+", s) or s.count(",") > 1 else s.replace(",", ".")
    elif s.count(".") > 1:
        s = s.replace(".", "")
    return Decimal(s), len(s.split(".")[1]) if "." in s else 0


def _unit(suffix):
    """Returns (multiplier, kind)."""
    s = (suffix or "").strip().lower()
    if not s:
        return Decimal(1), "number"
    if s in ("%", "percent", "per cent"):
        return Decimal("0.01"), "percent"
    if s in ("pp", "pts") or s.startswith("percentage point"):
        return Decimal("0.01"), "points"
    if s == "bps":
        return Decimal("0.0001"), "points"
    return Decimal(SCALES[s]), "number"


def find_numbers(text):
    """List every number in text, with value, rounding tolerance and position."""
    norm = (text or "").translate(ARABIC)  # one-to-one, so positions still match
    dates = [m.span() for m in DATE.finditer(norm)]
    out = []
    for m in NUM.finditer(norm):
        start, end = m.span()
        before = norm[:start]
        # Q3, FY26, B2B, A4: a label, not a figure. Anything less clear is kept, since a
        # number listed for no reason is easy to dismiss and a missed one is invisible.
        if not m["cur"] and re.search(r"(?:^|[^A-Za-z])(?!x$)[A-Za-z]{1,2}$", before):
            continue
        value, decimals = _plain(m["num"])
        mult, kind = _unit(m["suf"])
        sign = re.search(r"(?:^|[\s(:|])([-−–])\s?$", before)
        negative = bool(sign) and not re.search(r"\d\s?[-−–]\s?$", before) and not re.search(r"\s[-−–]\s$", before)
        if norm.strip() == f"({m.group(0).strip()})":
            negative = True
        if negative:
            value = -value
        hint = None
        if any(a < end and start < b for a, b in dates):
            hint = "date or time"
        elif not m["cur"] and not m["suf"] and re.fullmatch(r"(19|20)\d\d", m["num"]):
            hint = "maybe a year"
        out.append({
            "raw": text[start:end].strip(), "start": start, "end": end,
            "value": value * mult, "tol": Decimal(5) * Decimal(10) ** (-decimals - 1) * mult,
            "mult": mult, "decimals": decimals, "kind": kind, "hint": hint,
            "_suf": m["suf"], "_num": abs(value),
        })
    # "10-15%" and "4 to 5 million": the first number shares the second's unit
    for a, b in zip(out, out[1:]):
        if not a["_suf"] and b["_suf"] and not a["hint"] and re.fullmatch(r"\s?(?:[-−–]|to)\s?", norm[a["end"]:b["start"]]):
            a.update(value=a["value"] * b["mult"], tol=a["tol"] * b["mult"], mult=b["mult"], kind=b["kind"])
    for n in out:
        del n["_suf"], n["_num"]
    return out
