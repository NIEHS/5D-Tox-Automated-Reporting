#!/usr/bin/env bash
# tooling/test_instance.sh — the TEST instance: a copy of the app that stays as
# it is while work goes on in the dev instance.
#
#   dev   the main checkout (branch main), port 9000: changes with every edit,
#         build and restart.
#   test  a second checkout beside it (<main>-test), port 9100: ONE commit,
#         detached, with its own Python environment (so its own bmdx-pipe), its
#         own built interface, and its own studies and outputs (<main>-test-data).
#         Nothing done in dev reaches it until `promote`.
#
# What test still shares with dev, by link: the untracked reference files of the
# main checkout (assets, fonts, knowledge-base files). They are read, not
# written, by the app; a change to them shows in both.
#
# Where things are is worked out from where this script is, so it runs the same
# in the sandbox and on a host; each can be set instead:
#   BMDX_MAIN_DIR   the main checkout        (default: the repository this script belongs to)
#   BMDX_TEST_DIR   test's checkout          (default: <main>-test)
#   BMDX_TEST_DATA  test's studies, outputs  (default: <main>-test-data)
#   BMDX_TEST_PORT  test's port              (default: 9100)
#
# Until 2026-12-11 dev was a second, sparse checkout of the branch ui-redesign,
# and this script took its file rules and its links from there. That branch is
# merged into main: promote now takes `main` and makes a full checkout.
#
# Usage:
#   tooling/test_instance.sh promote [REF]   # put REF (default: main) on test: check out, sync, build, restart
#   tooling/test_instance.sh start | stop | status
#       start reads $DATA/instance.env when there is one: the instance's own settings,
#       one NAME=value per line.
#   tooling/test_instance.sh copy-studies [--replace]
#       copy dev's studies into test's store. Refuses when test already holds
#       studies unless --replace, which first moves test's store aside (kept).
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# the main checkout: where the repository's own .git folder is (this script may
# be run from test's copy of it, which is a worktree of the same repository)
MAIN="${BMDX_MAIN_DIR:-$(dirname "$(git -C "$HERE" rev-parse --path-format=absolute --git-common-dir)")}"
TEST="${BMDX_TEST_DIR:-$MAIN-test}"
DATA="${BMDX_TEST_DATA:-$MAIN-test-data}"
PORT="${BMDX_TEST_PORT:-9100}"
# never mirrored from dev: test has its own of each
OWN='^(sessions|sessions_archive|output|tmp|workspaces|\.venv|\.claude|ui/node_modules|ui/dist)(/|$)'
# never mirrored either: what a running dev leaves behind, and what tools cache
NEVER='(^|/)(__pycache__|node_modules|\.pytest_cache|\.ruff_cache|\.ipynb_checkpoints|\.logs|\.git)(/|$)|\.(log|pid)$|^\.rlm-code|^jupyter-url\.txt$|\.duckdb\.wal$|tsconfig\.tsbuildinfo$'

up() { curl -s -o /dev/null -m 2 "http://127.0.0.1:$PORT/app/"; }

stop() {
  if [[ -f "$TEST/server.pid" ]] && kill "$(cat "$TEST/server.pid")" 2>/dev/null; then
    until ! up; do sleep 1; done
    echo "test: stopped"
  fi
  rm -f "$TEST/server.pid"
}

start() {
  [[ -x "$TEST/run-server.sh" ]] || { echo "test: nothing checked out; run 'promote' first" >&2; exit 1; }
  if up; then echo "test: port $PORT already answers; stop it first" >&2; exit 1; fi
  mkdir -p "$DATA/sessions" "$DATA/output"
  # settings of this instance, one NAME=value per line: kept
  # with its data, so a promote does not lose them
  if [[ -f "$DATA/instance.env" ]]; then set -a; . "$DATA/instance.env"; set +a; fi
  ( cd "$TEST"
    SESSIONS_DIR="$DATA/sessions" OUTPUT_DIR="$DATA/output" \
      BMDX_LOCAL_URL="http://127.0.0.1:$PORT" SSL_CERT_FILE=/etc/ssl/certs/ca-certificates.crt \
      setsid nohup ./run-server.sh --port "$PORT" > server.log 2>&1 < /dev/null &
    echo $! > server.pid )
  for _ in $(seq 90); do up && break; sleep 1; done
  up || { echo "test: did not come up; see $TEST/server.log" >&2; exit 1; }
  echo "test: up on $PORT at $(git -C "$TEST" log -1 --format='%h %s')"
}

shared() {
  # the untracked reference files of the main checkout, one per line: a folder
  # git tracks nothing in is named once, as the folder
  # (names as they are, unquoted; a person's own dot-files at the top of the
  # checkout are theirs, except the cache of fetched full texts the app reads)
  { git -C "$MAIN" -c core.quotePath=false ls-files --others --directory --no-empty-directory |
      sed 's:/$::' | grep -Ev "$OWN" | grep -Ev "$NEVER" | grep -Ev '^\.' || true
    [[ -e "$MAIN/.fulltext_cache" ]] && echo .fulltext_cache; } | sort -u
}

links() {
  # link each of them into test: never over a path that exists there
  shared | while IFS= read -r rel; do
    [[ -e "$TEST/$rel" || -L "$TEST/$rel" ]] && continue
    mkdir -p "$(dirname "$TEST/$rel")"
    ln -s "$MAIN/$rel" "$TEST/$rel"
  done
}

promote() {
  local ref="${1:-main}" sha
  sha="$(git -C "$MAIN" rev-parse --verify "$ref^{commit}")"
  if [[ ! -e "$TEST/.git" ]]; then
    git -C "$MAIN" worktree add --detach "$TEST" "$sha"
  else
    [[ -z "$(git -C "$TEST" status --porcelain --untracked-files=no)" ]] ||
      { echo "test: its checkout has edits; test is not edited in place" >&2; exit 1; }
    stop
    # a test made before 2026-12-11 left some files out (the earlier interface);
    # there is nothing to leave out now
    if [[ "$(git -C "$TEST" config --get core.sparseCheckout || true)" == "true" ]]; then
      git -C "$TEST" sparse-checkout disable
    fi
    git -C "$TEST" checkout --detach "$sha"
  fi
  links
  ( cd "$TEST" && uv sync --frozen --quiet )
  ( cd "$TEST/ui" && npm ci --silent && npm run build --silent && rm -f tsconfig.tsbuildinfo )
  start
}

copy_studies() {
  local src; src="$(readlink -f "$MAIN/sessions")"
  mkdir -p "$DATA"
  if [[ -d "$DATA/sessions" && -n "$(ls -A "$DATA/sessions" 2>/dev/null)" ]]; then
    [[ "${1:-}" == "--replace" ]] || { echo "test: its store holds studies; pass --replace to set it aside and copy dev's" >&2; exit 1; }
    local was_up=0; up && was_up=1; stop
    mv "$DATA/sessions" "$DATA/sessions.before-$(date +%Y%m%d-%H%M%S)"
    cp -a "$src" "$DATA/sessions"
    [[ $was_up == 1 ]] && start
  else
    local was_up=0; up && was_up=1; stop
    rm -rf "$DATA/sessions"; cp -a "$src" "$DATA/sessions"
    [[ $was_up == 1 ]] && start
  fi
  echo "test: $(ls "$DATA/sessions" | wc -l) studies copied from dev"
}

case "${1:-status}" in
  promote) shift; promote "$@" ;;
  start) start ;;
  stop) stop ;;
  copy-studies) shift; copy_studies "$@" ;;
  status)
    if [[ -e "$TEST/.git" ]]; then echo "test: $(git -C "$TEST" log -1 --format='%h %cd %s' --date=short)"; else echo "test: not made yet"; fi
    if up; then echo "test: up on $PORT"; else echo "test: not answering on $PORT"; fi
    echo "dev:  $(git -C "$MAIN" log -1 --format='%h %cd %s' --date=short)"
    ;;
  links-dry-run) shared ;;      # what `promote` would link into test, for a look
  *) sed -n 2,32p "$0"; exit 2 ;;
esac
