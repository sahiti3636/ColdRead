#!/usr/bin/env bash
# Bundle the code, push it to Kaggle, and log the push. Use --no-push to only bundle.
# KERNEL_MODE: formats (no model), full (model smoke test), develop (compare
# prompts on other formats), pilot (a scored run), develop_probe or probe (the same two for reasoning), lora_smoke (20 training steps),
# lora (the real training run, then both scorings), lora_recombination (the saved adapter on new formats).
# KERNEL_DIR picks the kernel: kernel (default) or kernel_recombination, which reads the training kernel's output.
# KERNEL_TIMEOUT_S caps the session on Kaggle's side, so a hung run cannot drain the quota.
set -euo pipefail
cd "$(dirname "$0")/.."

python3 scripts/bundle.py "${KERNEL_MODE:-full}" | tee /dev/stderr > results/last_bundle.txt
dir="${KERNEL_DIR:-kernel}"
[[ "$dir" == kernel ]] || cp kernel/run_pilot.py "$dir/run_pilot.py"
[[ "${1:-}" == "--no-push" ]] && exit 0

timeout_s="${KERNEL_TIMEOUT_S:-3600}"
out=$(kaggle kernels push -p "$dir/" --accelerator NvidiaTeslaT4 --timeout "$timeout_s" 2>&1) || true
echo "$out"
{
  echo "## $(date -u +%Y-%m-%dT%H:%M:%SZ)"
  cat results/last_bundle.txt
  echo "timeout: ${timeout_s} s"
  echo "$out"
  echo
} >> results/kernel_pushes.md
grep -q "successfully pushed" <<< "$out"
