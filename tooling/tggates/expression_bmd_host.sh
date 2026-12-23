#!/usr/bin/env bash
# Runs the Open TG-GATEs gene expression benchmark dose batch outside the sandbox, in a container
# of its own, so that a sandbox restart does not kill it.  Needs nothing but bash and the files in this
# repository: no Python, no virtual environment, no network.
#
#     tooling/tggates/expression_bmd_host.sh [workers] [rma|gcrma]     # default 11 workers, rma
#
# It does exactly what `expression_bmd.py one` does, minus the reading of the results: the same
# config, the same engine, the same files.  Afterwards, back in the sandbox,
#
#     .venv/bin/python -I tooling/tggates/expression_bmd.py reparse rma
#
# reads what the runs wrote and makes the per-probe tables, so nothing is lost by running here.
#
# Where this runs: NOT on the host's own filesystem.  /workspace is a named Docker volume
# (claude-sandbox-workspace), not a bind mount, so there is no host path to change into.  It is run
# instead from a second, detached container on that same volume, at these same paths, which is what
# makes it outlive a sandbox restart.  Only the Java runtime lives inside the sandbox image, so a
# copy of it is kept at tooling/jdk21 (made by `tooling/tggates/export_jdk.sh`); set BMDX_JAVA to
# use another one.  The container is started and stopped from the host, and cannot be seen or
# stopped from inside the sandbox.
#
# A run whose status says ok is left alone, so this can be stopped and started again, and it can
# take over from a batch that was running in the sandbox (or hand back to one).
set -u
cd "$(dirname "$0")/../.."
ROOT="$PWD"

WORKERS="${1:-11}"
WHICH="${2:-rma}"
THREADS="${BMDX_THREADS:-4}"
HEAP="${BMDX_HEAP:-6g}"
OUT="${TGGATES_OUT:-$ROOT/assets/open-tggates}"
JAVA="${BMDX_JAVA:-$ROOT/tooling/jdk21/bin/java}"
JAR="${BMDX_JAR:-$ROOT/../BMDExpress-Web-Edition/lib/bmdexpress3-3.0.0-SNAPSHOT.jar}"
DEPS="${BMDX_DEPS:-$ROOT/../BMDExpress-3/target/deps}"
NATIVE="${BMDX_NATIVE:-$ROOT/../BMDExpress-3}"
LIST="$OUT/expression/$WHICH/runs.txt"

for needed in "$JAVA" "$JAR" "$DEPS" "$NATIVE" "$LIST"; do
  [ -e "$needed" ] || { echo "not found: $needed" >&2; exit 1; }
done
"$JAVA" -version >/dev/null 2>&1 || { echo "cannot run: $JAVA" >&2; exit 1; }

export OUT WHICH THREADS HEAP JAVA JAR DEPS NATIVE ROOT

one() {
  relative="$1"
  data="$OUT/$relative"
  # <out>/expression/<which>/<kind of test>/<compound>/<name>
  name="$(basename "$relative" .txt)"
  compound="$(basename "$(dirname "$relative")")"
  kind="$(basename "$(dirname "$(dirname "$relative")")")"
  stem="$OUT/expression/$WHICH/$kind/$compound/$name"
  [ -s "$stem.status" ] && head -c2 "$stem.status" | grep -q '^ok' && return 0
  mkdir -p "$(dirname "$stem")" || return 0

  scratch="$(mktemp -d "${TMPDIR:-/tmp}/tggx-XXXXXXXX")" || return 0
  trap 'rm -rf "$scratch"' RETURN
  # BMDExpress refuses the "# Key: value" header (clinpath_bmd.py says why): a copy without it
  grep -v '^#' "$data" | grep -v '^[[:space:]]*$' > "$scratch/data.txt"

  cat > "$scratch/config.json" <<JSON
{
 "bm2FileName": "$stem.bm2",
 "jsonExportFileName": "$scratch/results.json",
 "overwrite": true,
 "expressionDataConfigs": [
  {"inputFileName": "$scratch/data.txt", "outputName": "data", "hasHeaders": true,
   "logTransformation": "BASE2", "platform": "generic"}
 ],
 "preFilterConfigs": [
  {"@type": "williams", "inputName": "data", "outputName": "williams",
   "pValueCutoff": 0.05, "useMultipleTestingCorrection": false, "filterOutControlGenes": true,
   "numberOfPermutations": 10000, "numberOfThreads": $THREADS,
   "useFoldChange": false, "foldChange": 0, "foldChangeLotel": 2.0, "pValueLotel": 0.05, "lotelTest": 2},
  {"@type": "curvefit", "inputCategory": "williams", "inputName": "williams", "outputName": "curvefit",
   "pValueCutoff": 0.05, "useMultipleTestingCorrection": false, "filterOutControlGenes": true,
   "bmrFactor": 3, "poly2BmrFactor": null, "constantVariance": true, "numberOfThreads": $THREADS,
   "modelConfigs": [{"@type":"hill"},{"@type":"power"},{"@type":"poly","degree":1},
                    {"@type":"exp","expModel":3},{"@type":"exp","expModel":5}],
   "useFoldChange": false, "foldChange": 0, "foldChangeLotel": 2.0, "pValueLotel": 0.05, "lotelTest": 2}
 ],
 "maConfigs": [
  {"method": 1, "inputCategory": "curvefit_prefilter", "inputName": "curvefit", "outputName": "bmd",
   "numberOfThreads": $THREADS,
   "modelConfigs": [{"@type":"hill"},{"@type":"power"},{"@type":"exp","expModel":3},{"@type":"exp","expModel":5}],
   "bmdsInputConfig": {"constantVariance": true, "bmrType": 2, "bmrFactor": 0.5,
                       "stepFunctionThreshold": 0.5}}
 ]
}
JSON
  cp "$scratch/config.json" "$stem.config.json"

  if timeout 10800 "$JAVA" "-Xmx$HEAP" "-Djava.library.path=$NATIVE" -cp "$JAR:$DEPS/*" \
       com.sciome.bmdexpress2.commandline.BMDExpressCommandLine analyze \
       --config-file "$scratch/config.json" 2>&1 \
     | tr '\r' '\n' | grep -v ' DEBUG ' | grep -v '%' | tail -c 20000 > "$stem.log" \
     && [ -s "$scratch/results.json" ]; then
    gzip -6 -c "$scratch/results.json" > "$stem.results.json.gz"
    # no counts here: `expression_bmd.py reparse` reads the results and writes them in
    echo "ok host" > "$stem.status"
  else
    echo "failed: the engine ended with no results" > "$stem.status"
  fi
}
export -f one

echo "$(date -u +%FT%TZ) starting $WORKERS at a time, $THREADS threads each, from $LIST"
tr '\n' '\0' < "$LIST" | xargs -0 -P "$WORKERS" -I{} bash -c 'one "$@"' _ {}

ok_n=$(find "$OUT/expression/$WHICH" -name '*.status' -exec grep -l '^ok' {} + 2>/dev/null | wc -l)
echo "$(date -u +%FT%TZ) finished: $ok_n of $(wc -l < "$LIST") runs ok"
echo "now, in the sandbox: .venv/bin/python -I tooling/tggates/expression_bmd.py reparse $WHICH"
