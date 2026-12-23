#!/usr/bin/env bash
# Puts a copy of the sandbox's Java runtime on the shared disk, so a batch can be run from the
# host (expression_bmd_host.sh) without Java being installed there.  Run once, in the sandbox.
#
#     tooling/tggates/export_jdk.sh
#
# It is the Liberica JDK 21 the image carries, about 650 MB, and it is self-contained: it needs
# only the usual C libraries, which any current Linux has.
set -u
cd "$(dirname "$0")/../.."
FROM="${BMDX_JDK_SOURCE:-/opt/liberica-jdk-21}"
TO="$PWD/tooling/jdk21"
[ -x "$FROM/bin/java" ] || { echo "no Java at $FROM" >&2; exit 1; }
if [ -x "$TO/bin/java" ]; then echo "already there: $TO"; else
  mkdir -p "$TO" && cp -a "$FROM/." "$TO/" && echo "copied $FROM -> $TO"
fi
"$TO/bin/java" -version
