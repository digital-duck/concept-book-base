#!/usr/bin/env bash
# Generate the concept pages that no book has yet, for every cb-* book, with
# Claude Sonnet 5.6, at level college, in English and Chinese.
#
#   bash batch_missing_nodes.sh                    # everything
#   DRY_RUN=1 bash batch_missing_nodes.sh          # list the jobs, run nothing
#   ONLY="cb-statistics cb-calculus" bash batch_missing_nodes.sh
#   LEVELS=core bash batch_missing_nodes.sh        # one level for every book
#   LANGS=en bash batch_missing_nodes.sh
#
# What a run does: batch_generate.py --cover-all builds every application, then the
# fewest other nodes needed so every node has a page. Targets already in a book's
# catalog.json (same level, language and model) are skipped, so the script can be
# stopped and started again: it carries on where it stopped.
#
# The folder is `sonnet` in every fork (batch_generate.py maps claude-sonnet-5-6 to
# it), the same folder the sites already read.
#
# Needs: the spl123 conda env, the Claude CLI logged in, SPL.py at
# ~/projects/digital-duck/SPL.py. Nothing is committed or deployed: see the end.

set -u
ROOT="$HOME/projects/digital-duck"
LLM="${LLM:-claude_cli:claude-sonnet-5-6}"
LANGS="${LANGS:-en,zh}"
LOGS="${LOGS:-$ROOT/batch_logs/$(date +%Y%m%d-%H%M%S)}"

# book | level (college for all; LEVELS=intro,core,... overrides it for every book)
BOOKS=(
  "cb-algorithms|college"
  "cb-calculus|college"
  "cb-chemistry|college"
  "cb-college-physics|college"
  "cb-data-science|college"
  "cb-data-structure|college"
  "cb-graph-network|college"
  "cb-linalg|college"
  "cb-statistics|college"
  "cb-world-powers|college"
  "cb_biology|college"
)
# Not listed: cb-jinqishen and cb-meta-health (every node already has a page),
# cb-zinets and cb-graph-intro (set aside).

source "$HOME/anaconda3/etc/profile.d/conda.sh" && conda activate spl123 || {
  echo "cannot activate the spl123 conda env" >&2; exit 1; }
mkdir -p "$LOGS"  # (a dry run leaves an empty-ish log folder too)

ok=(); failed=(); skipped=()
for entry in "${BOOKS[@]}"; do
  repo="${entry%%|*}"; levels="${LEVELS:-${entry#*|}}"
  if [ -n "${ONLY:-}" ] && [[ " $ONLY " != *" $repo "* ]]; then skipped+=("$repo"); continue; fi
  echo "=================================================================="
  echo "$repo  levels=$levels  langs=$LANGS  llm=$LLM"
  echo "=================================================================="
  # One run per language: the older batch_generate.py copies in the forks take a
  # single --language (a comma list would be treated as one language named "en,zh").
  rc=0
  for lang in ${LANGS//,/ }; do
    args=(--n-targets 0 --level "$levels" --language "$lang" --llm "$LLM")
    [ -n "${DRY_RUN:-}" ] && args+=(--dry-run)
    (cd "$ROOT/$repo" && python scripts/batch_generate.py generate "${args[@]}") 2>&1 | tee -a "$LOGS/$repo.log"
    r=${PIPESTATUS[0]}
    [ "$r" -ne 0 ] && rc=$r        # keep a failure of an earlier language
    [ "$r" -eq 75 ] && break
  done
  if   [ "$rc" -eq 0 ];  then ok+=("$repo")
  elif [ "$rc" -eq 75 ]; then
    failed+=("$repo (LLM session/rate limit)")
    echo; echo "LLM limit reached: stopping. Run the same command again later; finished pages are kept."
    break
  else failed+=("$repo (exit $rc)"); fi
done

echo; echo "=========================== summary ==========================="
echo "done:    ${ok[*]:-none}"
echo "failed:  ${failed[*]:-none}"
[ ${#skipped[@]} -gt 0 ] && echo "skipped: ${skipped[*]}"
echo "logs:    $LOGS"
if [ -z "${DRY_RUN:-}" ]; then cat <<'EOT'

Next, per book that gained pages: check, commit, deploy.
  cd ~/projects/digital-duck/<repo>
  git status --short | head          # new pages under public/domains/ and catalog.json
  npm run test:mobile                # builds, then checks phone layout and offline
  git add -A public/domains && git commit -m "Generate pages for every concept" && git push
  npm run deploy
EOT
fi
[ ${#failed[@]} -eq 0 ]
