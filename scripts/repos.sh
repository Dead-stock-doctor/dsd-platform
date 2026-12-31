#!/bin/sh
# The Makefile's multi-repo jobs (POSIX sh, so they run the same in CI, on macOS/Linux and in Git Bash):
#   sh scripts/repos.sh clone   clone every repo in repos.txt next to dsd-platform, or fast-forward it
#   sh scripts/repos.sh test    lint and test every repo (Python with uv, the web with npm), then this one
# DSD_GIT_BASE changes where the repos are cloned from (default https://github.com/dead-stock-doctor).
set -e
cd "$(dirname "$0")/.."
BASE=${DSD_GIT_BASE:-https://github.com/dead-stock-doctor}
REPOS=$(sed -e 's/#.*//' repos.txt | tr -s ' \n' '\n' | grep .)
case "$1" in
  clone)
    for r in $REPOS; do
      if [ -d "../$r/.git" ]; then echo "== $r: pull"; git -C "../$r" pull -q --ff-only
      else echo "== $r: clone"; git clone -q "$BASE/$r" "../$r"; fi
    done ;;
  test)
    failed=""
    for r in $REPOS; do
      echo "== $r"
      if [ -f "../$r/package.json" ]; then
        (cd "../$r" && npm ci --no-fund --no-audit --silent && npm run -s lint && npm test --silent) || failed="$failed $r"
      else
        (cd "../$r" && uv sync -q --frozen && uv run ruff check . && uv run pytest -q) || failed="$failed $r"
      fi
    done
    echo "== dsd-platform"
    (uv sync -q --frozen && uv run ruff check . && uv run pytest -q) || failed="$failed dsd-platform"
    if [ -n "$failed" ]; then echo "FAILED:$failed"; exit 1; fi
    echo "all repos passed" ;;
  *) echo "usage: sh scripts/repos.sh clone|test"; exit 2 ;;
esac
