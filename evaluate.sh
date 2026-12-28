#!/bin/sh
# Runs the evaluation and prints the results.
#   sh evaluate.sh              score the recorded test answers with the frozen policy (seconds, no model)
#   sh evaluate.sh --fresh 20   ask Patram again on 20 worn test pages, then score those
#   sh evaluate.sh --fresh      ask Patram again on every test page of all three sets, then score those
set -e
cd "$(dirname "$0")"
PY=python3; [ -x .venv/bin/python ] && PY=.venv/bin/python
if [ "$1" = "--fresh" ]; then
  $PY scripts/get_model.py
  if [ -n "$2" ]; then
    $PY eval/run.py data/stress --split test --pages "$2" --out "results/fresh-$2/stress.jsonl"
    exec $PY eval/report.py --answers "results/fresh-$2" --sets stress
  fi
  $PY eval/prepare.py
  for s in stress cord sroie; do $PY eval/run.py "data/$s" --split test --out "results/fresh/$s.jsonl"; done
  exec $PY eval/report.py --answers results/fresh
fi
$PY eval/report.py
