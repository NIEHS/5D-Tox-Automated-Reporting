#!/usr/bin/env bash
# Runs BMDExpress on every config that clinpath_bmd.py wrote, several at a time.
#
#     tooling/tggates/clinpath_bmd.sh [workers]      # default 24
#
# One run is one test at one time point for one kind of data.  Each writes <stem>.bm2,
# <stem>.results.json and <stem>.status beside its config; a run whose results file is
# already there is left alone, so the script can be stopped and started again.
set -u
cd "$(dirname "$0")/../.."

WORKERS="${1:-24}"
OUT="${TGGATES_OUT:-$PWD/assets/open-tggates}"
JAR="${BMDX_JAR:-/workspace/BMDExpress-Web-Edition/lib/bmdexpress3-3.0.0-SNAPSHOT.jar}"
DEPS="${BMDX_DEPS:-/workspace/BMDExpress-3/target/deps}"
NATIVE="${BMDX_NATIVE:-/workspace/BMDExpress-3}"
export PATH="/opt/liberica-jdk-21/bin:$PATH"
export JAR DEPS NATIVE

one() {
  config="$1"
  stem="${config%.config.json}"
  [ -s "$stem.results.json" ] && return 0
  if timeout 1800 java -Xmx2g -Djava.library.path="$NATIVE" -cp "$JAR:$DEPS/*" \
       com.sciome.bmdexpress2.commandline.BMDExpressCommandLine analyze --config-file "$config" \
       > "$stem.log" 2>&1 && [ -s "$stem.results.json" ]; then
    echo "ok" > "$stem.status"
  else
    echo "failed: $(grep -m1 -iE '^Error|Exception' "$stem.log" | cut -c1-200)" > "$stem.status"
  fi
}
export -f one

find "$OUT/clinpath" -name '*.config.json' | sort | xargs -P "$WORKERS" -I{} bash -c 'one "$@"' _ {}

done_n=$(find "$OUT/clinpath" -name '*.status' | wc -l)
ok_n=$(grep -l '^ok' $(find "$OUT/clinpath" -name '*.status') 2>/dev/null | wc -l)
echo "$done_n runs finished, $ok_n of them ok"
