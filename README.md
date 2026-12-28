# Thumbproof

**Cover a number with your thumb. If the AI still says it, it wasn't reading.**

An entry for the Patram Innovision Hackathon by BharatGen, Track 3: Zero silent errors.
Patram 1.5 reads the document. Every value comes back **accepted**, **for a person to check**, or **blank**.

> Work in progress on 28 December 2026. Results are added here once the runs are finished.

## How a value is checked

1. **Ask.** Patram reads the value, and may say "not found".
2. **Find.** Is that value printed anywhere on the page? A separate box finder supplies positions only.
3. **Cover.** The spot is covered and Patram is asked again. A value it was really reading goes away.
4. **Close up.** Patram reads that spot again, cut away from the rest of the page.

A small calibrated score turns these into the three answers. Its cut-off is chosen on calibration pages only.

## Run it

On an Apple-silicon Mac with 16 GB:

```bash
uv venv --python 3.12 .venv && uv pip install --python .venv/bin/python -r requirements.txt
.venv/bin/python scripts/get_model.py          # 4.6 GB, checksums verified
.venv/bin/python eval/run.py data/stress --split calib
```

On a free Colab GPU: [open the notebook](https://colab.research.google.com/github/AK-deploy/thumbproof/blob/main/notebooks/thumbproof_colab.ipynb).

## Data

- `data/stress`: 140 synthetic Indian documents drawn by `thumbproof/stress.py`. Every name and number is made up.
- CORD v2 and SROIE 2019 receipts (CC BY 4.0), fetched by `eval/prepare.py`.

Apache-2.0. See `NOTICE` for the work this builds on.
