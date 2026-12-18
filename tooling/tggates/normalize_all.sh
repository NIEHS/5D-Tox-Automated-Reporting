#!/usr/bin/env bash
# tooling/tggates/normalize_all.sh — every CEL zip of the Open TG-GATEs archive,
# normalized, several at a time. Zips already done are skipped, so it can be
# started again after an interruption.
#
#   tooling/tggates/normalize_all.sh [rma|gcrma] [workers]
#
#   TGGATES_ARCHIVE  the archive            (default: /data/open-tggates-archive)
#   TGGATES_OUT      where the results go   (default: <repo>/assets/open-tggates)
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
METHOD="${1:-rma}"; WORKERS="${2:-16}"
ARCHIVE="${TGGATES_ARCHIVE:-/data/open-tggates-archive}"
OUT="${TGGATES_OUT:-$(cd "$HERE/../.." && pwd)/assets/open-tggates}"
export METHOD SCRATCH="$OUT/.scratch"
mkdir -p "$OUT/.scratch" "$OUT/normalized/$METHOD"
cd /tmp
# the folder of a zip below the archive names its kind: Rat/in_vivo/Liver/Single -> Rat.in_vivo.Liver.Single
find "$ARCHIVE" -mindepth 2 -name '*.zip' | sort | while IFS= read -r zip; do
  kind="$(dirname "${zip#"$ARCHIVE"/}" | tr / .)"
  printf '%s\0%s\0' "$zip" "$OUT/normalized/$METHOD/$kind"
done | xargs -0 -n 2 -P "$WORKERS" sh -c \
  'nice Rscript "$0" --zip "$1" --out "$2" --method "$METHOD" --scratch "$SCRATCH" 2>&1 | grep -E "^(done|FAILED|there already|Error)" || echo "FAILED: $1 (no result line)"' \
  "$HERE/normalize_cel.R" 2>/dev/null || true
echo "ALL DONE $(date +%H:%M:%S)"
