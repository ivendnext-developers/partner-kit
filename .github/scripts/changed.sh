#!/usr/bin/env bash
# Which of CI's code jobs this pull request needs, decided inside each job so the job still runs and reports success
# (a required check that never reports leaves the pull request unable to merge).
#
#     bash .github/scripts/changed.sh tests api design ivn_py ivn_win     # the decisions this job reads
#
# Each name becomes a step output (name=true|false, read by the later steps' `if:`) and one printed line saying why.
# The safe default: everything runs when this is not a pull request (a push to main), when anything under .github/
# changed, or when the changed files cannot be listed. A rule runs its job when a file it reads is changed; the second
# pattern is for files that are only checked to exist, so only adding or removing one counts.
set -u

# RULE_<name>: paths whose change matters.  RULE_<name>_exist: paths whose adding or removing matters.
RULE_tests='^(samples|tools|contracts|api|needs)/|^kit/design/ivn-kit\.|^site/install\.|^recipes/manifest\.md$'   # what run_tests.py reads (the card tests, S28's and S13's copy of the design kit's files)
RULE_tests_exist='^(guide|recipes)/'                                                  # test_blank and the card check name these pages
RULE_api='^api/'
RULE_design='^kit/design/|^samples/.*\.(html|css|js)$'
RULE_ivn_py='^(tools|samples)/|^site/install\.|^recipes/manifest\.md$'   # the 3.9 job combines every sample into an app and runs test_blank
RULE_ivn_py_exist='^(guide|recipes|contracts/pages)/'
RULE_ivn_win='^tools/|^site/install\.|^samples/s11_approvals/'   # windows_smoke.py makes an app from s11

raw=$(mktemp); all=$(mktemp); ad=$(mktemp)
full=""
if [ "${GITHUB_EVENT_NAME:-}" != "pull_request" ]; then
  full="this is not a pull request"
elif ! git -c core.quotepath=off diff --name-status --no-renames "origin/${GITHUB_BASE_REF}...HEAD" > "$raw" 2>/dev/null; then
  full="the changed files could not be listed"
else
  cut -f2- "$raw" > "$all"
  grep -E "^[AD]	" "$raw" | cut -f2- > "$ad"
  grep -Eq '^\.github/' "$all" && full="the workflow or its scripts changed"
fi

for name in "$@"; do
  eval "edited=\${RULE_${name}:-}; exist=\${RULE_${name}_exist:-^\$}"
  [ -n "$edited" ] || { echo "changed.sh: no rule named $name" >&2; exit 2; }
  if [ -n "$full" ]; then run=true; why="$full"
  elif grep -Eq "$edited" "$all"; then run=true; why="changed: $(grep -E "$edited" "$all" | head -3 | paste -sd, -)"
  elif grep -Eq "$exist" "$ad"; then run=true; why="added or removed: $(grep -E "$exist" "$ad" | head -3 | paste -sd, -)"
  else run=false; why="no file this job reads is in this pull request ($(wc -l < "$all" | tr -d ' ') files changed)"
  fi
  echo "${name}=${run}" >> "${GITHUB_OUTPUT:-/dev/null}"
  if [ "$run" = true ]; then echo "$name: RUNS, $why"; else echo "$name: SKIPPED, $why"; fi
done
rm -f "$raw" "$all" "$ad"
