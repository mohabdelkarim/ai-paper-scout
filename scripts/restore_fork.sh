#!/usr/bin/env bash
# Each hosted runner starts with the upstream archive. Keep fork data separate.
set -euo pipefail
test "$GITHUB_REPOSITORY_OWNER" != mohabdelkarim
archive="$RUNNER_TEMP/scout-reports"
mkdir -p "$archive"
echo "SCOUT_ARCHIVE=$archive" >> "$GITHUB_ENV"
runs=$(gh api --method GET "repos/$GITHUB_REPOSITORY/actions/workflows/distill.yml/runs" \
  -f branch="$GITHUB_REF_NAME" -f status=success -f per_page=30 \
  --jq '.workflow_runs[] | select(.event=="schedule" or .event=="workflow_dispatch") | .id')
for run in $runs; do
  found=$(gh api "repos/$GITHUB_REPOSITORY/actions/runs/$run/artifacts" \
    --jq '.artifacts[] | select(.name=="fork-reports" and .expired==false) | .id')
  if test -n "$found"; then
    gh run download "$run" -n fork-reports -D "$archive"
    break
  fi
done
