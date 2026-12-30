# deck-check

**An agent skill that checks every number in a PowerPoint deck against the Excel, CSV or Word files it came from.**

Your AI made the deck. Who checked the numbers?

![A deck-check report: wrong numbers circled in red, with the correct value, a suggested fix and the source cell](docs/report.png)

You get one HTML page showing:

- **Wrong numbers**, circled, with the correct value, suggested wording and the source cell
- **False statements**, such as "sales grew in every region" when one fell
- **Claims with no source** in the files you gave it
- **Everything that matches**, each with its source cell and formula, so you can check the checker

## Install

You need Python 3.10 or newer, and three packages:

```
pip install python-pptx openpyxl python-docx
```

**Claude Code**, as a plugin:

```
claude plugin marketplace add MinaSaad1/deck-check
claude plugin install deck-check@deck-check
```

**Claude Code, Codex, Cursor and other agents**, with the [skills CLI](https://github.com/vercel-labs/skills) (needs Node.js):

```
npx skills add MinaSaad1/deck-check
```

**By hand:** copy `skills/deck-check` into `~/.claude/skills/`.

I have tested it with Claude only. It uses the standard `SKILL.md` format, so other agents should be able to run it. If you try one, please open an issue and say how it went.

## Use

Ask in plain words:

> Check board-pack.pptx against finance.xlsx and survey.docx before I send it.

To try it now, use the made-up files in [`demo`](demo). The deck has five planted errors. The finished report is [`demo/deck-check-report.html`](demo/deck-check-report.html): download it and open it in a browser.

## How it works

1. A script lists every number in the deck: text, tables, charts, SmartArt and speaker notes.
2. The agent reads each one and decides what it means and which source cell it should come from.
3. A script reads those cells, does the maths, compares, and writes the report.

The agent never judges a sum by eye. The script won't write a report until every number it listed has a source, a "no source" with a reason, or a "not a claim" with a reason. Nothing is skipped silently.

It knows that 4.2M matches 4,183,000, that "up 5%" and "up 5 points" are different claims, and that a source sheet may be in thousands. It reads Arabic digits too.

## Does it find more errors than just asking?

Not in my tests. I gave fresh Claude agents two made-up decks with planted errors, without telling them about the errors.

| | With deck-check | Same model, no skill |
|---|---|---|
| Small deck, 40 numbers | 5 of 5 | 5 of 5 |
| Large deck, 258 numbers | 12 of 12 | 12 of 12 |
| False alarms | 0 | 0 |

A strong model already catches these. What the skill adds is proof: every number accounted for, each with a cell and a formula you can open and check, in the same report every time.

This is a small test: one run per box, plus a second run of the large deck on a later version of the skill, with the same result. I haven't tried smaller models. The large deck and its answer key are in [`benchmark`](benchmark) if you want to run it yourself.

## Limits

- **The agent picks the source cell, and it can pick the wrong one.** That is why the report shows it. Look at the cell before you rely on a result.
- **Pictures are not read.** The report lists them so someone can look. This includes charts pasted as images.
- **Your files are read by the AI model you use.** The scripts make no network requests, but the agent sees the deck and the sources. Follow your company's data rules.
- **Formulas need saved results.** If a workbook was made by code and never opened in Excel, open it and save it once.
- `.pptx` decks only, with `.xlsx`, `.xlsm`, `.csv` or `.docx` sources.

## Contributing

The most useful thing you can send is a number it reads wrongly or a deck layout it misses. Please make a small file with made-up data rather than sharing a real deck.

```
pip install -r requirements.txt
python -m unittest discover tests
```

## Licence

[MIT](LICENSE). Made by [Mina Saad](https://mina-saad.com). This is an independent project, not affiliated with or endorsed by Anthropic or Microsoft.
