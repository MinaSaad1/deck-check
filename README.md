<div align="center">

# deck-check

**Check every number in your slides before you send them.**

A free skill for Claude that checks your PowerPoint against the Excel and Word files it came from.

[What it catches](#what-it-catches) · [How it works](#how-it-works) · [Get started](#get-started) · [Try the demo](#try-it-on-the-demo) · [Questions](#questions-people-ask)

<img src="docs/images/poster.png" width="560" alt="Your AI made the deck. Who checked the numbers? The slide says 7,210. Cell B6 of the Excel file says 7,120. Every number, traced to its source cell.">

</div>

## Why use it

You can already ask Claude to check a deck, and it does that well. What you usually don't get is the source of every number, so you can't see what it checked. deck-check gives you a report that accounts for each one it finds.

<img src="docs/images/why.png" alt="Just asking: you get the errors it noticed. With deck-check: you get proof for each number, with the cell it came from.">

## What it catches

These are real results from the two made-up test decks in this repo.

<img src="docs/images/what-it-catches.png" alt="Six mistakes. Swapped digits: 7,210 should be 7,120. Wrong direction: grew 2.4% should be fell 2.4%. Lost unit: EGP 1 should be EGP 877. Percent or points: up 6% should be up 6 points. Old draft figure: 2,822 should be 2,706. Untrue statement: in every region should be 4 of 5 regions.">

It also lists every claim that has **no source** in the files you gave it.

## How it works

<img src="docs/images/how-it-works.png" alt="Step 1, you share your slides and the Excel or Word files behind them. Step 2, Claude matches each number to the cell it came from. Step 3, a script does the maths, compares, and writes the report.">

Claude never judges a sum by eye. The script does all the maths, and it won't write a report until every number it found is accounted for.

## How to read the report

You get one web page that you can open in any browser and send to a colleague.

<img src="docs/images/read-the-report.png" alt="A report with five labels. 1, the score: wrong, no source, match. 2, the problem, circled on the slide's own words. 3, the right value. 4, suggested wording. 5, the exact cells used.">

## Get started

### In the Claude app, no coding needed

1. **Download** [deck-check.zip](https://github.com/MinaSaad1/deck-check/raw/main/download/deck-check.zip). Don't unzip it.
2. **Turn on file creation** in Claude: Settings, then Capabilities, then "Code execution and file creation".
3. **Upload the ZIP** at [claude.ai/plugins](https://claude.ai/plugins): click Add, then Upload plugin.
4. **Start a chat**, attach your slides and the files behind them, and paste this:

```
Check my slides against these files.
```

> [!NOTE]
> I have tested deck-check in Claude Code, not yet in the Claude app. The steps above follow [Claude's own guide](https://support.claude.com/en/articles/12512180-using-skills-in-claude). If something doesn't work, please [tell me](https://github.com/MinaSaad1/deck-check/issues).

### In Claude Code

```
claude plugin marketplace add MinaSaad1/deck-check
claude plugin install deck-check@deck-check
```

## Try it on the demo

No deck to hand? Use this made-up coffee company. Its slides hide **five mistakes**.

| Download | What it is |
|---|---|
| [Slides](https://github.com/MinaSaad1/deck-check/raw/main/demo/sunbird-q3-review.pptx) | The quarterly review to check |
| [Excel file](https://github.com/MinaSaad1/deck-check/raw/main/demo/sunbird-sales.xlsx) | The sales figures behind it |
| [Word file](https://github.com/MinaSaad1/deck-check/raw/main/demo/customer-survey.docx) | The customer survey behind it |
| [Finished report](demo/deck-check-report.html) | What you should get. Download it, then open it in your browser |

## Questions people ask

**Will it change my slides?**<br>No. It only writes a report. Claude can fix the slides afterwards if you ask.

**Is my data safe?**<br>Claude reads the files, as with anything you share with it. The scripts send nothing anywhere. Follow your company's rules on what you can share.

**Can it be wrong?**<br>Yes. Claude chooses the source cell and can pick the wrong one. The report shows the cell so you can check.

**What does it miss?**<br>Numbers inside pictures, including charts pasted as images. It lists those pictures so you can look yourself.

**Which files work?**<br>PowerPoint (`.pptx`), checked against Excel (`.xlsx`, `.xlsm`), CSV or Word (`.docx`).

**Does it read Arabic?**<br>It reads Arabic digits, such as ٤٢. I haven't tested a full Arabic deck yet.

**What does it cost?**<br>deck-check is free. You need a Claude account.

## Does it find more mistakes than Claude alone?

**Not in my tests.** I hid 17 mistakes in two made-up decks. Claude found all 17 with the skill, and all 17 without it.

| | With deck-check | Claude alone |
|---|:---:|:---:|
| Small deck, 40 numbers | 5 of 5 | 5 of 5 |
| Large deck, 258 numbers | 12 of 12 | 12 of 12 |
| False alarms | 0 | 0 |
| A source cell shown for every match | Yes | Not by default |

So use it for the proof, not for sharper eyes. This is a small test, and I haven't tried a real company deck or smaller Claude models yet. The large deck and its answers are in [`benchmark`](benchmark) if you want to run it yourself.

## For developers

<details>
<summary><b>Other ways to install</b></summary>

You need Python 3.10 or newer, and three packages:

```
pip install python-pptx openpyxl python-docx
```

With the [skills CLI](https://github.com/vercel-labs/skills), for Claude Code, Codex, Cursor and others (needs Node.js):

```
npx skills add MinaSaad1/deck-check
```

By hand: copy `skills/deck-check` into `~/.claude/skills/`.

I have tested it with Claude only. It uses the standard `SKILL.md` format, so other agents should be able to run it.

</details>

<details>
<summary><b>How the checking works</b></summary>

1. `extract.py` lists every number in the text, tables, charts, SmartArt and speaker notes.
2. The agent writes a plan that links each number to source cells and a formula, or gives a reason why it has no source or isn't a claim.
3. `check.py` reads those cells, calculates, compares with the right rounding, and writes the report. It refuses if any number has no entry.

Formulas need saved results. If a workbook was made by code and never opened in Excel, open it and save it once.

</details>

<details>
<summary><b>Contributing</b></summary>

The most useful thing you can send is a number it reads wrongly or a slide layout it misses. Please make a small file with made-up data rather than sharing a real deck.

```
pip install -r requirements.txt
python -m unittest discover tests
```

After changing the skill, run `python tools/make_zip.py` to rebuild the download.

</details>

---

<div align="center">

Made by [Mina Saad](https://mina-saad.com) · [MIT licence](LICENSE) · Independent project, not affiliated with or endorsed by Anthropic or Microsoft

</div>
