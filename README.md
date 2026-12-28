# Thumbproof

**Cover a number with your thumb. If the AI still says it, it wasn't reading.**

[Try it](https://thumbproof.vercel.app) | [Film]({{FILM}}) | [Two-page write-up](docs/thumbproof-writeup.pdf) | [Run it on a free GPU](https://colab.research.google.com/github/AK-deploy/thumbproof/blob/main/notebooks/thumbproof_colab.ipynb)

Patram Innovision Hackathon by BharatGen, Track 3: Zero silent errors.

Patram 1.5 reads a document. Thumbproof gives every value one of three marks:

| Mark | Meaning |
|---|---|
| Thumbprint | accept: use it |
| Check | review: a person looks, with the reason |
| Not found | abstain: Patram says it isn't there |

![A tilted mark sheet: three marks read from the wrong row are held back](docs/marksheet.png)

## Results

{{RESULTS}}

![Share of answers accepted against share of them wrong](docs/tradeoff.svg)

## How a value is checked

Every value comes from Patram. A small text finder (RapidOCR) supplies positions, and its text is only ever compared, never given as an answer.

1. **Ask.** Patram reads the value, and may say "not found".
2. **Cover.** The spot is covered and Patram is asked again. A value it was reading goes away.
3. **Cover everything else.** Patram reads only that spot, cut out of the page.
4. **Look along the line.** Is the value on the line that carries its name? The page is straightened first.
5. **Look across the page.** Do the amounts add up? Was one number given for two fields?

Anything that speaks against a value is a strike:

| Strike | Wrong answers among those flagged, on calibration pages |
|---|--:|
| Nowhere on the page | 24 of 65 |
| Still said while covered | 0 of 15 |
| Changes when covered | 9 of 37 |
| Stands on another line | 8 of 21 |
| No such label on the page | 24 of 60 |
| Close-up reads differently | 3 of 26 |
| Gaps between the digits | 3 of 5 |
| One number, two fields | 12 of 26 |
| **No strike at all** | 6 of 865 |

No wrong answer was still said while covered: most of those 15 were printed twice, or followed from the other amounts. The wrong ones had no spot to cover, or changed once it was covered.

Confidence, strikes, sums and doubts go into one small score with five fitted numbers. The cut-off is the loosest one whose error rate stays under 1% with 95% confidence on calibration pages. It was frozen before any test page was scored ([`eval/policy.json`](eval/policy.json)).

## Run it

**Print the results** from the recorded answers. Any computer, a few seconds, no model:

```bash
git clone https://github.com/AK-deploy/thumbproof && cd thumbproof
pip install numpy pillow rapidfuzz
sh evaluate.sh
```

**Ask Patram again** (Apple-silicon Mac with 16 GB; the 4.6 GB model is fetched once and its checksums are verified):

```bash
uv venv --python 3.12 .venv && uv pip install --python .venv/bin/python -r requirements.txt
sh evaluate.sh --fresh 20    # 20 worn test pages
sh evaluate.sh --fresh       # every test page
```

**Check your own page:**

```bash
.venv/bin/python -m thumbproof serve                      # opens the web page with a + for your own page
.venv/bin/python -m thumbproof bill.jpg --out checked/    # or in the terminal
```

No Mac? The [notebook](https://colab.research.google.com/github/AK-deploy/thumbproof/blob/main/notebooks/thumbproof_colab.ipynb) does all of this on a free T4.

## Where it fails

{{FAILS}}

## Data

- `data/stress`: 140 synthetic Indian documents (electricity bills, school fee receipts, mark sheets, tax invoices, ration receipts), drawn by `thumbproof/stress.py`: clean, blurred, tilted, photocopied, shadowed, filled in by hand, and with planted instructions. Every name and number is made up.
- [CORD v2](https://huggingface.co/datasets/naver-clova-ix/cord-v2) and [SROIE 2019](https://huggingface.co/datasets/jsdnrs/ICDAR2019-SROIE) receipts, both CC BY 4.0, fetched by `eval/prepare.py`. A field the CORD annotators did not mark counts as not on the page. One receipt photo from CORD is shown in the demo.
- Half of our pages, CORD's validation split and 60 SROIE training pages are for calibration. Test pages were used once.

## Layout

| Path | What it holds |
|---|---|
| `thumbproof/thumb.py` | cover, ask again, close-ups |
| `thumbproof/place.py`, `relate.py` | the line test, sums, repeats |
| `thumbproof/decide.py` | strikes, score, cut-off |
| `eval/run.py`, `eval/report.py` | record answers, score them |
| `results/` | every raw answer Patram gave |
| `web/` | the page |

Apache-2.0. See [`NOTICE`](NOTICE) for the work this builds on. Built with Claude Code.
