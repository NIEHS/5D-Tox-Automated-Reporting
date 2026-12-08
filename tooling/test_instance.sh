#!/usr/bin/env bash
# tooling/test_instance.sh — the TEST instance: a copy of the app that stays as
# it is while work goes on in the dev instance.
#
#   dev   /workspace/rlm-bmdx-ui (branch ui-redesign), port 9000: changes with every
#         edit, build and restart.
#   test  /workspace/rlm-bmdx-test, port 9100: a checkout of ONE commit, detached,
#         with its own Python environment (so its own bmdx-pipe), its own built
#         interface, and its own studies and outputs in /workspace/rlm-bmdx-test-data.
#         Nothing done in dev reaches it until `promote`.
#
# What test still shares with dev, by link: the untracked reference files of the
# main repository (assets, fonts, knowledge-base files, caches). They are read,
# not written, by the app; a change to them shows in both.
#
# Usage:
#   tooling/test_instance.sh promote [REF]   # put REF (default: ui-redesign) on test: check out, sync, build, restart
#   tooling/test_instance.sh start | stop | status
#       start reads $DATA/instance.env when there is one: the instance's own settings,
#       one NAME=value per line (BMDX_PEOPLE=1 switches the people system on).
#   tooling/test_instance.sh copy-studies [--replace]
#       copy dev's studies into test's store. Refuses when test already holds
#       studies unless --replace, which first moves test's store aside (kept).
set -euo pipefail

MAIN=/workspace/rlm-bmdx
DEV=/workspace/rlm-bmdx-ui
TEST="${BMDX_TEST_DIR:-/workspace/rlm-bmdx-test}"
DATA="${BMDX_TEST_DATA:-/workspace/rlm-bmdx-test-data}"
PORT="${BMDX_TEST_PORT:-9100}"
# never mirrored from dev: test has its own of each
OWN='^\./(sessions|sessions_archive|output|tmp|workspaces|\.venv|\.claude|ui/node_modules|ui/dist)(/|$)'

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
  # settings of this instance, one NAME=value per line (e.g. BMDX_PEOPLE=1): kept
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

links() {
  # the untracked reference files dev links in from the main repository
  ( cd "$DEV" && find . -type l -not -path './ui/node_modules/*' -not -path './.venv/*' ) | grep -Ev "$OWN" |
    while read -r rel; do
      [[ -e "$TEST/$rel" || -L "$TEST/$rel" ]] && continue
      mkdir -p "$(dirname "$TEST/$rel")"
      ln -s "$(readlink "$DEV/$rel")" "$TEST/$rel"
    done
}

promote() {
  local ref="${1:-ui-redesign}" sha
  sha="$(git -C "$MAIN" rev-parse --verify "$ref^{commit}")"
  if [[ ! -e "$TEST/.git" ]]; then
    git -C "$MAIN" worktree add --detach --no-checkout "$TEST" "$sha"
    # the same files as dev: the old front ends are absent
    mapfile -t patterns < <(git -C "$DEV" sparse-checkout list)
    git -C "$TEST" sparse-checkout set --no-cone "${patterns[@]}"
    git -C "$TEST" checkout --detach "$sha"
  else
    [[ -z "$(git -C "$TEST" status --porcelain --untracked-files=no)" ]] ||
      { echo "test: its checkout has edits; test is not edited in place" >&2; exit 1; }
    stop
    git -C "$TEST" checkout --detach "$sha"
  fi
  links
  ( cd "$TEST" && uv sync --frozen --quiet )
  ( cd "$TEST/ui" && npm ci --silent && npm run build --silent && rm -f tsconfig.tsbuildinfo )
  start
}

copy_studies() {
  local src; src="$(readlink -f "$DEV/sessions")"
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
    echo "dev:  $(git -C "$DEV" log -1 --format='%h %cd %s' --date=short)"
    ;;
  *) sed -n 2,22p "$0"; exit 2 ;;
esac
