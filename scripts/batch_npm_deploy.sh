#!/usr/bin/env bash
# After batch_missing_nodes.sh: for every cb-* book, test, commit the new pages and deploy.
#
#   bash scripts/batch_npm_deploy.sh                       # all books
#   DRY_RUN=1 bash scripts/batch_npm_deploy.sh             # show what each book would do, change nothing
#   ONLY="cb-calculus cb-zinets" bash scripts/batch_npm_deploy.sh
#   SKIP_TESTS=1 bash scripts/batch_npm_deploy.sh          # no `npm run test:mobile`
#   NO_PUSH=1 ...                                          # commit but do not push
#   NO_DEPLOY=1 ...                                        # test, commit, push; no npm run deploy
#
# Per book, in order (a book that fails a step is skipped, the next one still runs):
#   1. refuse if the book is not on main, or a page folder name has a comma
#      (the old "en,zh" mistake), or a generation run is still going
#   2. npm run test:mobile   (builds, then checks phone layout, scripts and offline)
#   3. git add public/domains && git commit && git push   (only if there is something new)
#   4. npm run deploy
#
# Only public/domains is committed: logs, scratch files and source edits are never
# added. cb-jinqishen and cb-meta-health have no new pages but are still tested and
# deployed (a deploy with nothing new is harmless). cb-zinets has no generated pages
# here; it is deployed as it stands. cb-graph-intro is left out on purpose.

set -u
ROOT="$HOME/projects/digital-duck"
BOOKS=(
  cb-algorithms cb-calculus cb-chemistry cb-college-physics cb-data-science
  cb-data-structure cb-graph-network cb-jinqishen cb-linalg cb-meta-health
  cb-statistics cb-world-powers cb_biology cb-zinets
)
LOGS="${LOGS:-$ROOT/deploy_logs/$(date +%Y%m%d-%H%M%S)}"

if [ -z "${FORCE:-}" ] && pgrep -f 'batch_generate.py|batch_missing_nodes.sh|spl3 run' >/dev/null; then
  echo "A generation run is still going. Wait for it to finish (or FORCE=1)." >&2; exit 1
fi
[ -z "${DRY_RUN:-}" ] && mkdir -p "$LOGS"

ok=(); failed=(); skipped=(); unchanged=()
fail() { failed+=("$repo ($1)"); echo "  FAILED: $1"; }

for repo in "${BOOKS[@]}"; do
  if [ -n "${ONLY:-}" ] && [[ " $ONLY " != *" $repo "* ]]; then skipped+=("$repo"); continue; fi
  echo "=================================================================="
  echo "$repo"
  echo "=================================================================="
  dir="$ROOT/$repo"
  [ -d "$dir/.git" ] || { fail "not a git repo"; continue; }
  cd "$dir" || { fail "cannot cd"; continue; }

  branch=$(git branch --show-current)
  [ "$branch" = "main" ] || { fail "on branch '$branch', not main"; continue; }

  # A page folder named like "college.en,zh" is the old comma-language mistake;
  # empty ones are harmless leftovers, any page inside one blocks the book.
  bad=$(find public/domains -type f -regex '.*/output/[a-z]+\.[a-z]+,[^/]*/.*' 2>/dev/null | head -3)
  [ -z "$bad" ] || { fail "pages in a comma-language folder: $bad"; continue; }

  new=$(git status --short -- public/domains | wc -l)
  echo "  new or changed under public/domains: $new"
  if [ -n "${DRY_RUN:-}" ]; then
    git status --short -- public/domains | sed -n '1,5p;s/^/    /'
    echo "  (dry run: would test, commit, push, deploy)"; ok+=("$repo"); continue
  fi

  if [ -z "${SKIP_TESTS:-}" ]; then
    echo "  -- npm run test:mobile"
    npm run test:mobile >"$LOGS/$repo.test.log" 2>&1
    test_rc=$?
    grep -E '^(ok|FAIL|skip)' "$LOGS/$repo.test.log" | sed 's/^/     /'
    if [ "$test_rc" -ne 0 ] || grep -q '^FAIL' "$LOGS/$repo.test.log"; then
      fail "test:mobile (see $LOGS/$repo.test.log)"; continue
    fi
  fi

  if [ "$new" -gt 0 ]; then
    echo "  -- commit"
    git add -A -- public/domains
    git commit -q -m "Generate pages for every concept (batch_missing_nodes)

Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>" || { fail "git commit"; continue; }
    if [ -z "${NO_PUSH:-}" ]; then
      git push -q origin HEAD 2>&1 | tail -2
      [ "${PIPESTATUS[0]}" -eq 0 ] || { fail "git push"; continue; }
    fi
  else
    unchanged+=("$repo")
  fi

  if [ -z "${NO_DEPLOY:-}" ]; then
    echo "  -- npm run deploy"
    npm run deploy >"$LOGS/$repo.deploy.log" 2>&1
    if [ $? -ne 0 ] || ! grep -q 'Published\|Homepage' "$LOGS/$repo.deploy.log"; then
      fail "deploy (see $LOGS/$repo.deploy.log)"; continue
    fi
    echo "  published: https://digital-duck.github.io/$repo/"
  fi
  ok+=("$repo")
done

echo; echo "=========================== summary ==========================="
echo "done:       ${ok[*]:-none}"
echo "no new pages (deployed anyway): ${unchanged[*]:-none}"
echo "failed:     ${failed[*]:-none}"
[ ${#skipped[@]} -gt 0 ] && echo "skipped:    ${skipped[*]}"
[ -z "${DRY_RUN:-}" ] && echo "logs:       $LOGS"
[ ${#failed[@]} -eq 0 ]
