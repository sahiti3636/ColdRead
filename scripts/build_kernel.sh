#!/usr/bin/env bash
# Bundle the code, push it to Kaggle, and log the push. Use --no-push to only bundle.
# KERNEL_MODE: formats (no model), full (model smoke test) or pilot (the scored run).
# KERNEL_TIMEOUT_S caps the session on Kaggle's side, so a hung run cannot drain the quota.
set -euo pipefail
cd "$(dirname "$0")/.."

python3 scripts/bundle.py "${KERNEL_MODE:-full}" | tee /dev/stderr > results/last_bundle.txt
[[ "${1:-}" == "--no-push" ]] && exit 0

out=$(kaggle kernels push -p kernel/ --accelerator NvidiaTeslaT4 --timeout "${KERNEL_TIMEOUT_S:-3600}" 2>&1) || true
echo "$out"
{
  echo "## $(date -u +%Y-%m-%dT%H:%M:%SZ)"
  cat results/last_bundle.txt
  echo "$out"
  echo
} >> results/kernel_pushes.md
grep -q "successfully pushed" <<< "$out"
