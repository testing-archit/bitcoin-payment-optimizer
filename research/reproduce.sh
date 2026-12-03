#!/usr/bin/env bash
# Reproduce every experiment and rebuild the paper. Run from the project root.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PY="$ROOT/.venv/bin/python"
cd "$ROOT"

FEES="$ROOT/data/historical/fees"
LN="$ROOT/data/historical/lightning"
mkdir -p "$FEES" "$LN"

if [ ! -f "$FEES/feerates_3y.json" ]; then
  curl -sSL -o "$FEES/feerates_3y.json" "https://mempool.emzy.de/api/v1/mining/blocks/fee-rates/3y"
fi
if [ ! -f "$FEES/blocks_halving_2024.json" ]; then
  # The calm window is "the latest 2,016 blocks", so a re-download moves it in time.
  "$PY" research/fetch_blocks.py
fi
if [ ! -f "$LN/20230716.gml.geo" ]; then
  [ -f "$LN/snapshots.geo.zip" ] || curl -sSL -o "$LN/snapshots.geo.zip" "https://dataverse.harvard.edu/api/access/datafile/12510549"
  unzip -o -q "$LN/snapshots.geo.zip" 20230716.gml.geo -d "$LN"
fi

cd "$ROOT/research"
"$PY" exp_fee_replay.py
"$PY" exp_fee_frontier.py
"$PY" exp_coinselect.py
"$PY" exp_synthetic.py
"$PY" exp_sensitivity.py
"$PY" exp_ln_routing.py 300
"$PY" exp_longitudinal.py
"$PY" exp_scaling.py
"$PY" make_figures.py

cd "$ROOT/paper"
tectonic -X compile paper.tex
echo "Done: paper/paper.pdf"
