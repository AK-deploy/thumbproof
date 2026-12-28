#!/bin/sh
# Work through "set:split" jobs one at a time ("set:split:--reverse" starts from the end), only while the Mac has memory to spare and no Ollama model is loaded.
cd "$(dirname "$0")/.." || exit 1
for job in "$@"; do
  set=$(echo "$job" | cut -d: -f1); split=$(echo "$job" | cut -d: -f2); extra=$(echo "$job:" | cut -d: -f3); log="results/$set.$split.log"; fails=0
  while :; do
    free=$(memory_pressure | sed -n 's/.*percentage: \([0-9]*\)%.*/\1/p')
    if [ "$free" -ge 40 ] && [ "$(ollama ps 2>/dev/null | wc -l)" -le 1 ]; then
      PYTHONUNBUFFERED=1 .venv/bin/python eval/run.py "data/$set" --split "$split" --budget 300 --min-free 20 $extra > "$log.last" 2>&1; code=$?
      cat "$log.last" >> "$log"
      grep -q '^complete$' "$log.last" && break
      if [ $code -ne 0 ]; then fails=$((fails + 1)); [ $fails -ge 3 ] && { echo "FAILED $job"; tail -5 "$log.last"; exit 1; }; fi
    fi
    sleep 15
  done
  echo "done $job: $(wc -l < "results/$set.jsonl") pages saved"
done
