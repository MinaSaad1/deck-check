"""One self-contained HTML page: light, printable, no network requests."""
from html import escape as e
from pathlib import Path

CSS = """
:root{--ink:#1d2433;--soft:#5b6475;--line:#dfe3ea;--paper:#fff;--bg:#f5f6f8;--red:#c8201f;--redbg:#fdeeed;--green:#17704a;--amber:#8a5a00;--amberbg:#fdf4dd}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.5 "Segoe UI",system-ui,-apple-system,"Noto Sans Arabic",sans-serif;color-scheme:light}
main{max-width:920px;margin:0 auto;padding:40px 24px 64px}h1{font-size:34px;line-height:1.2;margin:4px 0 8px;letter-spacing:-.01em}
h2{font-size:20px;margin:40px 0 12px}.soft{color:var(--soft)}.file{overflow-wrap:anywhere}
.counts{display:flex;flex-wrap:wrap;gap:8px 28px;margin:20px 0 0;padding:0;list-style:none}.counts b{font-size:26px;display:block;line-height:1.2}
.red b{color:var(--red)}.green b{color:var(--green)}.amber b{color:var(--amber)}
.fix,.slide{background:var(--paper);border:1px solid var(--line);border-radius:10px;margin:0 0 12px}
.fix{padding:18px 20px}.fix p{margin:0}.quote{font-size:19px;overflow-wrap:anywhere}.answer{margin-top:10px!important}.answer strong{color:var(--red)}
mark{background:none;color:inherit;font-weight:700;white-space:nowrap}
mark.wrong{color:var(--red);border:2.5px solid var(--red);border-radius:50%/55%;padding:1px 9px 2px;margin:0 2px;display:inline-block;transform:rotate(-1.5deg)}
mark.ok{color:var(--green)}mark.no_source{background:var(--amberbg);color:var(--amber);padding:0 4px;border-radius:3px}
.fix .try{margin-top:4px;color:var(--green);font-weight:600}
.src{font-size:14px;color:var(--soft);margin-top:6px!important;overflow-wrap:anywhere}code{font:13px/1.4 Consolas,"SF Mono",monospace;color:var(--ink)}
.slide summary{padding:12px 20px}.slide summary span{font-weight:400;margin-left:8px;font-size:14px}.row{display:grid;grid-template-columns:92px 1fr;gap:4px 16px;padding:12px 20px;border-top:1px solid var(--line)}
.row p{margin:0;overflow-wrap:anywhere}.tag{font-size:14px;font-weight:600}.tag.ok{color:var(--green)}.tag.wrong{color:var(--red)}.tag.no_source{color:var(--amber)}
details:not(.slide){margin-top:16px}summary{cursor:pointer;font-weight:600}li{margin:4px 0}
@media(max-width:560px){main{padding:24px 16px 48px}h1{font-size:27px}.row{grid-template-columns:1fr}}
@media print{body{background:#fff}.fix,.row{break-inside:avoid}}
"""
TAG = {"ok": "Matches", "wrong": "Wrong", "no_source": "No source"}
TRUTH = {"ok": "True", "wrong": "Not true"}
HOW = {"about": "allowed 5% because the deck says about", "at_least": "deck claims at least this", "at_most": "deck claims at most this"}


def quote(c):
    """The sentence as written, with this number marked. Long text is trimmed around it."""
    t, a, b = c["text"], c["start"], c["end"]
    lo, hi = max(0, a - 140), min(len(t), b + 140)
    body = ("…" if lo else "") + e(t[lo:a]) + f'<mark class="{c["status"]}">{e(t[a:b])}</mark>' + e(t[b:hi]) + ("…" if hi < len(t) else "")
    ctx = f'<span class="soft">{e(c["context"])}:</span> ' if c["context"] else ""
    return f'<bdi>{ctx}{body}</bdi>'


def sources(item):
    parts = []
    for r in item.get("refs", []):
        bits = f'<code>{e(r["ref"])}</code> = {e(r["value"])}'
        if r["label"].strip(" …"):
            bits += f' <bdi>({e(r["label"])})</bdi>'
        if r["hidden"]:
            bits += " (hidden sheet)"
        parts.append((f'{e(r["name"])}: ' if len(item["refs"]) > 1 else "") + bits)
    out = "<br>".join(parts)
    names = [r["name"] for r in item.get("refs", [])]
    if item.get("expr") and [item["expr"]] != names:
        out += f'<br>Calculated as <code>{e(item["expr"])}</code>'
    if item.get("compare") in HOW:
        out += f'<br>{HOW[item["compare"]]}'
    if item.get("why"):
        out += f'<br>{e(item["why"])}'
    return out.removeprefix("<br>")


def suggest(item):
    return f'<p class="try">Suggested: <bdi>{e(item["suggest"])}</bdi></p>' if item.get("suggest") else ""


def render(data, claims, statements):
    n = lambda s: sum(c["status"] == s for c in claims) + sum(x["status"] == s for x in statements)
    wrong, ok, none = n("wrong"), n("ok"), n("no_source")
    checked = wrong + ok + none
    deck = Path(data["deck"]).name
    if wrong:
        head = f"{wrong} of {checked} claims {'does' if wrong == 1 else 'do'} not match the source"
    elif none:
        head = f"No wrong claims found, but {none} {'has' if none == 1 else 'have'} no source"
    elif checked:
        head = f"All {checked} claims match the source"
    else:
        head = "This deck has no numbers to check"
    h = [f'<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
         f'<title>Deck check: {e(deck)}</title><style>{CSS}</style></head><body><main>'
         f'<div class="soft file">{e(deck)} checked against {e(", ".join(Path(p).name for p in data["sources"]))}</div><h1>{head}</h1>'
         f'<ul class="counts"><li class="red"><b>{wrong}</b>wrong</li><li class="amber"><b>{none}</b>no source found</li>'
         f'<li class="green"><b>{ok}</b>match</li></ul>']
    bad = [("c", c) for c in claims if c["status"] == "wrong"] + [("s", s) for s in statements if s["status"] == "wrong"]
    if bad:
        h.append("<h2>Fix these</h2>")
        for kind, x in sorted(bad, key=lambda b: b[1]["slide"]):
            if kind == "c":
                hint = f' <span class="soft">({e(x["hint2"])})</span>' if x["hint2"] else ""
                h.append(f'<div class="fix"><p class="soft">Slide {x["slide"]}, {e(x["where"])}</p><p class="quote">{quote(x)}</p>'
                         f'<p class="answer">The source gives <strong>{e(x["actual_text"])}</strong>{hint}</p>{suggest(x)}<p class="src">{sources(x)}</p></div>')
            else:
                h.append(f'<div class="fix"><p class="soft">Slide {x["slide"]}, statement</p><p class="quote"><bdi>{e(x["text"])}</bdi></p>'
                         f'<p class="answer"><strong>The source does not support this</strong></p>{suggest(x)}<p class="src">{sources(x)}</p></div>')
    h.append("<h2>Every claim, slide by slide</h2>")
    for s in sorted({c["slide"] for c in claims if c["status"] != "not_a_claim"} | {x["slide"] for x in statements}):
        here = [x["status"] for x in claims + statements if x["slide"] == s]
        tally = ", ".join(f"{here.count(k)} {w}" for k, w in (("wrong", "wrong"), ("no_source", "no source"), ("ok", "match")) if k in here)
        is_open = " open" if "wrong" in here or "no_source" in here else ""
        h.append(f'<details class="slide"{is_open}><summary>Slide {s} <span class="soft">{tally}</span></summary>')
        for c in claims:
            if c["slide"] == s and c["status"] != "not_a_claim":
                fix = f'Source gives {e(c["actual_text"])}<br>' if c["status"] == "wrong" else ""
                h.append(f'<div class="row"><span class="tag {c["status"]}">{TAG[c["status"]]}</span><div><p>{quote(c)}</p><p class="src">{fix}{sources(c)}</p></div></div>')
        for x in statements:
            if x["slide"] == s:
                h.append(f'<div class="row"><span class="tag {x["status"]}">{TRUTH[x["status"]]}</span><div><p><bdi>{e(x["text"])}</bdi></p><p class="src">{sources(x)}</p></div></div>')
        h.append("</details>")
    if data["warnings"]:
        h.append("<h2>Not checked</h2><ul>" + "".join(f"<li>{e(w)}</li>" for w in data["warnings"]) + "</ul>")
    skipped = [c for c in claims if c["status"] == "not_a_claim"]
    if skipped:
        h.append(f'<details><summary>{len(skipped)} numbers skipped because they are not claims</summary><ul>'
                 + "".join(f'<li>Slide {c["slide"]}: {quote(c)} <span class="soft">{e(c["why"])}</span></li>' for c in skipped) + "</ul></details>")
    h.append('<p class="soft" style="margin-top:40px">The maths was recalculated by code from the source files. An AI chose which source cell each claim refers to, so check the cell shown before you rely on a result.</p></main></body></html>')
    return "".join(h)
