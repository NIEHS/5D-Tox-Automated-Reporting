#!/usr/bin/env bash
# tooling/ui_team_worktree.sh — a worktree for one agent of the interface's build
# team (docs/ui-redesign/TEAM.md).
#
#   <main>/../ui-team/<name>/              the worktree, on branch ui-<name>
#   <main>/../ui-team/_scratch/<name>/     its scratch SESSIONS_DIR / OUTPUT_DIR / screenshots
#
# The worktree branches from main (or BASE) and is a full checkout.  The
# untracked data of the main checkout (sessions/, .venv, assets, …) is linked
# in, because the code reads it by path; sessions/ stays read-only by the
# team's rules, and an agent's own studies go in its scratch folder.
#
# Until 2026-12-11 a worktree branched from ui-redesign and left the earlier
# interface off disk (docs/ui-redesign/WALL.md is the record).  That branch is
# merged and the earlier interface retired: there is nothing to leave out.
#
# `remove` removes the worktree only; its branch is kept (the orchestrator merges
# or deletes branches deliberately).
#
# Usage:
#   tooling/ui_team_worktree.sh add NAME [BASE]
#   tooling/ui_team_worktree.sh relink NAME   (add the data links an older worktree lacks)
#   tooling/ui_team_worktree.sh remove NAME
#   tooling/ui_team_worktree.sh list
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# the main checkout: where the repository's own .git folder is (this script may
# be run from a worktree's copy of it)
SRC="$(dirname "$(git -C "$HERE" rev-parse --path-format=absolute --git-common-dir)")"
ROOT="${BMDX_UI_TEAM_DIR:-$(dirname "$SRC")/ui-team}"
# never linked: what a running app or a tool leaves behind, and what an agent
# must have of its own (outputs, the built interface, its dependencies)
NEVER='(^|/)(__pycache__|\.pytest_cache|\.ruff_cache|\.ipynb_checkpoints|\.logs|\.git)(/|$)|\.(log|pid)$|^\.rlm-code|^jupyter-url\.txt$|\.duckdb\.wal$|tsconfig\.tsbuildinfo$|^(output|tmp|workspaces|\.claude|ui/dist)(/|$)'
CMD="${1:-}"
NAME="${2:-}"

usage() { echo "usage: $0 add NAME [BASE] | relink NAME | remove NAME | list" >&2; exit 2; }

# The untracked data of the main checkout, one path per line: a folder git
# tracks nothing in is named once, as the folder (names as they are, unquoted).
data_links() {
  git -C "$SRC" -c core.quotePath=false ls-files --others --directory --no-empty-directory |
    sed 's:/$::' | grep -Ev "$NEVER" || true
}

# Link them into worktree $1: never over a path that exists there.
link_data() {
  local wt="$1" rel
  data_links | while IFS= read -r rel; do
    [[ -e "$wt/$rel" || -L "$wt/$rel" ]] && continue
    mkdir -p "$wt/$(dirname "$rel")"
    ln -s "$SRC/$rel" "$wt/$rel"
  done
}

case "$CMD" in
  list)
    git -C "$SRC" worktree list | grep -F "$ROOT/" || true
    ;;
  add)
    [[ "$NAME" =~ ^[A-Za-z0-9_-]+$ ]] || usage
    BASE="${3:-main}"
    WT="$ROOT/$NAME"
    BRANCH="ui-$NAME"
    [[ -e "$WT" ]] && { echo "$WT already exists" >&2; exit 1; }
    mkdir -p "$ROOT" "$ROOT/_scratch/$NAME"/{sessions,output}

    git -C "$SRC" worktree add -b "$BRANCH" "$WT" "$BASE"
    link_data "$WT"

    echo "worktree  $WT  (branch $BRANCH, from $BASE)"
    echo "scratch   $ROOT/_scratch/$NAME  (SESSIONS_DIR=…/sessions OUTPUT_DIR=…/output)"
    ;;
  relink)
    # Add the data links an older worktree lacks (nested ones came later).
    [[ "$NAME" =~ ^[A-Za-z0-9_-]+$ ]] || usage
    WT="$ROOT/$NAME"
    [[ -d "$WT" ]] || { echo "no worktree $WT" >&2; exit 1; }
    link_data "$WT"
    ;;
  remove)
    [[ "$NAME" =~ ^[A-Za-z0-9_-]+$ ]] || usage
    WT="$ROOT/$NAME"
    # Drop the data links `add` made (they read as untracked files); anything
    # else uncommitted still makes `git worktree remove` refuse, as it should.
    data_links | while IFS= read -r rel; do
      [[ -L "$WT/$rel" ]] && rm "$WT/$rel"
    done
    git -C "$SRC" worktree remove "$WT"
    echo "removed $ROOT/$NAME (branch ui-$NAME kept)"
    ;;
  *) usage ;;
esac
