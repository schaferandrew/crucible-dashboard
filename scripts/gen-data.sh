#!/usr/bin/env bash
# Generates static/data from the local bundle, using the Crucible ref in .crucible-version.
# Needs git and uv. Output: .cache/site-data, linked to static/data.
set -euo pipefail
cd "$(dirname "$0")/.."
ref="$(grep -v '^[[:space:]]*#' .crucible-version | grep -v '^[[:space:]]*$' | head -n 1 | tr -d '[:space:]')"
mkdir -p .cache
if [[ ! -d .cache/crucible/.git ]]; then
  git init -q .cache/crucible
  git -C .cache/crucible remote add origin https://github.com/schaferandrew/crucible.git
fi
git -C .cache/crucible fetch -q --depth 1 origin "$ref"
git -C .cache/crucible checkout -q --detach FETCH_HEAD
rm -rf .cache/site-data
# Corrections are uploaded as timestamped fragments; fold them before the build reads anything
node scripts/merge-corrections.mjs --bundle bundle
uv run --project .cache/crucible crucible site-data \
  --bundle bundle --outputs bundle/outputs \
  --display bundle/display.yml --fallbacks bundle/fallbacks.yml \
  --out .cache/site-data
CRUCIBLE_SITE_DATA="$PWD/.cache/site-data" node scripts/link-data.mjs
