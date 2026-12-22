#!/usr/bin/env bash
# Runs BMDExpress on every gene expression run expression_bmd.py listed, several at a time.
#
#     tooling/tggates/expression_bmd.sh [workers] [rma|gcrma]      # default 11 workers, rma
#
# One run is one test in one organ at one time point (one to two CPU hours for 31,000 probe
# sets; 2,306 runs to a normalization).  The animal studies run first.  A run whose status
# says ok is left alone, so the script can be stopped and started again; a failed run is
# tried again.  Each run uses BMDX_THREADS threads (default 4).
set -u
cd "$(dirname "$0")/../.."

WORKERS="${1:-11}"
WHICH="${2:-rma}"
OUT="${TGGATES_OUT:-$PWD/assets/open-tggates}"
LIST="$OUT/expression/$WHICH/runs.txt"
[ -s "$LIST" ] || { echo "no list of runs: python -I tooling/tggates/expression_bmd.py configs $WHICH"; exit 1; }

tr '\n' '\0' < "$LIST" | xargs -0 -P "$WORKERS" -I{} .venv/bin/python -I tooling/tggates/expression_bmd.py one "$WHICH" {}

ok_n=$(find "$OUT/expression/$WHICH" -name '*.status' -exec grep -l '^ok' {} + 2>/dev/null | wc -l)
echo "$(date -u +%FT%TZ) finished: $ok_n of $(wc -l < "$LIST") runs ok"
