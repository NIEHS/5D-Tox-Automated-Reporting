#!/usr/bin/env bash
# tooling/tggates/pathology_catreg.sh — CatReg on every input file that
# `pathology_catreg.py inputs` wrote, several at a time.
#
#   tooling/tggates/pathology_catreg.sh [workers] [by_time]
#
#   CATREG_CODE   the folder of CatReg 3.1.0.7's R scripts, as unpacked from EPA's installer
#                 (default: <repo>/assets/catreg/extracted/CatReg_31)
#   TGGATES_OUT   default: <repo>/assets/open-tggates
#
# Settings, the same for every fit: cumulative odds model, logit link, log10 dose
# and log10 time, background response NOT assumed zero, extra risk, BMR 0.1,
# one-sided 95% bounds. Each fit leaves <input>.otx, <input>_summary.csv,
# <input>.log (CatReg's messages) and <input>.status (whether it ran through).
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "$HERE/../.." && pwd)"
WORKERS="${1:-32}"
SET="catreg${2:+_$2}"
export OUT="${TGGATES_OUT:-$REPO/assets/open-tggates}"
export CODE="${CATREG_CODE:-$REPO/assets/catreg/extracted/CatReg_31}"
export RUN="$HERE/catreg_run.R"
mkdir -p "$OUT/.scratch"
cd /tmp
"$REPO/.venv/bin/python" -I - "$OUT/index/${SET}_units.csv" <<'PY' |
import csv, sys
for row in csv.DictReader(open(sys.argv[1], encoding="utf-8")):
    if row["FITTED"] == "yes":
        print("\0".join([row["FILE"], row["TIME_COLUMN"], row["TIMES"], str(int(float(row["SEVS"])))]), end="\0")
PY
xargs -0 -n 4 -P "$WORKERS" sh -c '
  f="$OUT/$0"
  timeout 600 Rscript "$RUN" --input "$f" --code "$CODE" --time "$1" --times "$2" --sevs "$3" --scratch "$OUT/.scratch" \
    > "${f%.csv}.status" 2>/dev/null || echo "$(basename "${f%.csv}") | stopped: no result within 10 minutes, or R ended" > "${f%.csv}.status"'
echo "ALL DONE $(date +%H:%M:%S): $(find "$OUT/$SET" -name '*.status' | wc -l) fits"
