"""Step 2. Recalculate every matched number and write the report.

  python check.py work/ [--report deck-check-report.html]

Reads work/claims.json and work/matches.json. Refuses to write a report while any
number is unaccounted for or any formula cannot be calculated.
"""
import argparse
import ast
import json
import operator as op
import re
import sys

sys.dont_write_bytecode = True  # leave no cache files in the skill folder
from pathlib import Path

from report import render
from sources import SourceError, Sources

OPS = {ast.Add: op.add, ast.Sub: op.sub, ast.Mult: op.mul, ast.Div: op.truediv,
       ast.USub: op.neg, ast.UAdd: op.pos,
       ast.Gt: op.gt, ast.GtE: op.ge, ast.Lt: op.lt, ast.LtE: op.le, ast.Eq: op.eq}
FUNCS = {"sum": sum, "min": min, "max": max, "abs": abs, "count": lambda v: sum(v) if all(isinstance(x, bool) for x in v) else len(v), "avg": lambda v: sum(v) / len(v)}
NEEDS_LIST = {"sum", "count", "avg"}


def calc(expr, names):
    """Arithmetic only: no attribute access, no other calls, nothing to execute."""
    def ev(n):
        if isinstance(n, ast.Expression):
            return ev(n.body)
        if isinstance(n, ast.Constant) and type(n.value) in (int, float):
            return n.value
        if isinstance(n, ast.Name):
            if n.id not in names:
                raise SourceError(f"'{n.id}' is not in refs")
            return names[n.id]
        if isinstance(n, (ast.BinOp, ast.UnaryOp)) and type(n.op) in OPS:
            args = [ev(n.left), ev(n.right)] if isinstance(n, ast.BinOp) else [ev(n.operand)]
            size = {len(x) for x in args if isinstance(x, list)}
            if not size:
                return OPS[type(n.op)](*args)
            if len(size) > 1:
                raise SourceError(f"ranges of different lengths ({' and '.join(map(str, sorted(size)))}) in one sum")
            return [OPS[type(n.op)](*row) for row in zip(*(x if isinstance(x, list) else [x] * max(size) for x in args))]
        if isinstance(n, ast.Compare) and all(type(o) in OPS for o in n.ops):
            vals = [ev(x) for x in [n.left, *n.comparators]]
            size = {len(x) for x in vals if isinstance(x, list)}
            if size:
                if len(vals) != 2 or len(size) > 1:
                    raise SourceError("compare two ranges of the same length, or a range with one value")
                a, b = (x if isinstance(x, list) else [x] * max(size) for x in vals)
                return [OPS[type(n.ops[0])](x, y) for x, y in zip(a, b)]
            return all(OPS[type(o)](a, b) for o, a, b in zip(n.ops, vals, vals[1:]))
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in FUNCS and not n.keywords:
            args = [ev(x) for x in n.args]
            if n.func.id in NEEDS_LIST or len(args) == 1 and isinstance(args[0], list):
                args = [[y for x in args for y in (x if isinstance(x, list) else [x])]]
            return FUNCS[n.func.id](*args)
        raise SourceError("only + - * /, comparisons, and sum avg min max count abs are allowed")
    try:
        return ev(ast.parse(expr.strip(), mode="eval"))
    except SyntaxError:
        raise SourceError(f"cannot read the formula '{expr}'")
    except ZeroDivisionError:
        raise SourceError(f"'{expr}' divides by zero")


def expand(ids, known):
    out = []
    for x in [ids] if isinstance(ids, str) else ids:
        m = re.fullmatch(r"s(\d+)\.(\d+)\.\.s(\d+)\.(\d+)", x.replace(" ", ""))
        if m and m[1] == m[3]:
            out += [f"s{m[1]}.{k}" for k in range(int(m[2]), int(m[4]) + 1)]
        else:
            out.append(x)
    bad = [x for x in out if x not in known]
    if bad:
        raise SourceError(f"unknown number id {', '.join(bad)}")
    return out


def show(value, c):
    """The source value, written the way the deck writes it, with one extra decimal if needed."""
    v = value / float(c["mult"])
    places = c["decimals"] + (abs(round(v, c["decimals"]) - v) > 1e-9)
    if abs(round(v, places) - float(c["value"]) / float(c["mult"])) < 1e-9:
        places += 2  # otherwise a wrong figure and the right one could look the same
    text = f"{v:,.{places}f}"
    m = re.match(r"(\D*)[\d.,\u00a0\u202f٠-٩٫٬]*\d(.*)", c["raw"], re.S)
    unit = m[2] if m else ""
    if not unit:
        unit = {"0.01": "%", "1000": "K", "1000000": "M", "1000000000": "B"}.get(str(c["mult"]), "")
    return f"{m[1] if m else ''}{text}{unit}"


def judge(c, actual, compare):
    want, tol = float(c["value"]), float(c["tol"])
    slack = tol + 1e-9 * max(1, abs(want))
    if compare == "at_least":
        return actual >= want - slack
    if compare == "at_most":
        return actual <= want + slack
    if compare == "about":
        slack = max(slack, 0.05 * abs(want))
    return abs(actual - want) <= slack


def unit_hint(c, actual):
    want = float(c["value"])
    if not want or not actual:
        return None
    for k in (100, 1000, 10**6):
        for f in (k, 1 / k):
            if abs(actual / f - want) <= float(c["tol"]) * 1.0001:
                return f"about {k:,}x apart, so a unit looks wrong"
    if abs(actual + want) <= float(c["tol"]) * 1.0001:
        return "right size, opposite direction"
    return None


def run(work):
    data = json.loads((work / "claims.json").read_text(encoding="utf-8"))
    plan = json.loads((work / "matches.json").read_text(encoding="utf-8-sig"))
    src = Sources(data["sources"])
    claims = {c["id"]: c for c in data["claims"]}
    errors, seen = [], set()

    def fetch(refs):
        got = {k: src.get(r) for k, r in refs.items()}
        names = {k: g["values"][0] if g["single"] else g["values"] for k, g in got.items()}
        shown = [{"ref": refs[k], "label": g["label"], "name": k, "hidden": g["hidden"],
                  "value": f"{g['values'][0]:,.10g}" if g["single"] else f"{len(g['values'])} values"} for k, g in got.items()]
        return names, shown

    for i, m in enumerate(plan.get("matches", []), 1):
        try:
            ids = expand(m["ids"], claims)
            dup = [x for x in ids if x in seen]
            if dup:
                raise SourceError(f"{', '.join(dup)} already has a match")
            seen.update(ids)
            why, status = m.get("why", ""), m.get("status")
            if status:
                if status not in ("no_source", "not_a_claim"):
                    raise SourceError(f"status must be no_source or not_a_claim, not '{status}'")
                if not why:
                    raise SourceError("say why")
                for x in ids:
                    claims[x].update(status=status, why=why)
                continue
            compare = m.get("compare", "exact")
            if compare not in ("exact", "about", "at_least", "at_most"):
                raise SourceError(f"compare cannot be '{compare}'")
            if "each" in m:
                ranges = {k: src.get(r) for k, r in (m["each"] if isinstance(m["each"], dict) else {"x": m["each"]}).items()}
                for k, g in ranges.items():
                    if len(g["values"]) != len(ids):
                        raise SourceError(f"{len(ids)} numbers but {len(g['values'])} source values for {k}")
                extra, shown = fetch(m.get("refs", {}))
                rows = [({**extra, **{k: g["values"][j] for k, g in ranges.items()}},
                         [{"ref": g["cells"][j][0], "label": g["cells"][j][1], "name": k, "hidden": g["hidden"],
                           "value": f"{g['values'][j]:,.10g}"} for k, g in ranges.items()] + shown) for j in range(len(ids))]
                expr = m.get("expr", "x")
            else:
                if not m.get("refs"):
                    raise SourceError("needs refs, each, or a status")
                names, shown = fetch(m["refs"])
                rows = [(names, shown)] * len(ids)
                expr = m.get("expr") or (next(iter(names)) if len(names) == 1 else None)
                if not expr:
                    raise SourceError("several refs need an expr")
            for x, (names, shown) in zip(ids, rows):
                c, actual = claims[x], calc(expr, names)
                if isinstance(actual, (bool, list)):
                    raise SourceError(f"'{expr}' must give one number" + (". Put sum(), avg(), min(), max() or count() around the range" if isinstance(actual, list) else ""))
                ok = judge(c, actual, compare)
                c.update(status="ok" if ok else "wrong", why=why, suggest=m.get("suggest"), expr=expr, refs=shown, compare=compare,
                         actual=actual, actual_text=show(actual, c), hint2=None if ok else unit_hint(c, actual))
        except (SourceError, KeyError, TypeError) as e:
            errors.append(f"match {i} ({m.get('ids')}): {'missing ' if isinstance(e, KeyError) else ''}{e}")

    statements = []
    for i, s in enumerate(plan.get("statements", []), 1):
        try:
            names, shown = fetch(s["refs"])
            result = calc(s["expr"], names)
            if not isinstance(result, bool):
                raise SourceError("a statement needs one true or false answer, such as a > b, min(new/old) > 1 or count(a > b) == 6")
            statements.append({**s, "refs": shown, "status": "ok" if result else "wrong"})
        except (SourceError, KeyError, TypeError) as e:
            errors.append(f"statement {i}: {'missing ' if isinstance(e, KeyError) else ''}{e}")
    left = [x for x in claims if x not in seen]
    if left:
        errors.append(f"{len(left)} numbers have no entry yet: {', '.join(left)}")
    if errors:
        sys.exit("No report written. Fix matches.json:\n- " + "\n- ".join(errors))
    return data, list(claims.values()), statements


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("work", type=Path)
    ap.add_argument("--report", type=Path)
    a = ap.parse_args()
    try:
        data, claims, statements = run(a.work)
    except (SourceError, FileNotFoundError, json.JSONDecodeError) as e:
        sys.exit(f"No report written. {type(e).__name__}: {e}")
    out = a.report or a.work / "deck-check-report.html"
    out.write_text(render(data, claims, statements), encoding="utf-8")
    n = lambda s: sum(c["status"] == s for c in claims + statements)
    print(f"{n('ok') + n('wrong') + n('no_source')} claims checked (including {len(statements)} statements): "
          f"{n('wrong')} wrong, {n('no_source')} no source, {n('ok')} match. {n('not_a_claim')} numbers skipped.")
    for c in claims:
        if c["status"] == "wrong":
            print(f"WRONG {c['id']} (slide {c['slide']}, {c['where']}): deck says {c['raw']}, source gives {c['actual_text']}"
                  + (f" [{c['hint2']}]" if c["hint2"] else ""))
        elif c["status"] == "no_source":
            print(f"NO SOURCE {c['id']} (slide {c['slide']}): {c['raw']} - {c['why']}")
    for s in statements:
        if s["status"] == "wrong":
            print(f"FALSE (slide {s['slide']}): {s['text']}")
    print("Report:", out.resolve())


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
