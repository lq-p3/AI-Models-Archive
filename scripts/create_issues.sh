#!/usr/bin/env bash
# Create the roadmap issues on GitHub (requires: gh auth login).
# Usage: scripts/create_issues.sh [owner/repo]
set -euo pipefail
REPO="${1:-lq-p3/AI-Models-Archive}"

for label in task enhancement chore; do
  gh label create "$label" --repo "$REPO" --force >/dev/null
done

issue() { gh issue create --repo "$REPO" --title "$1" --label "$2" --body "$3"; }

issue "Verify and register the existing Qwen2.5-1.5B archive" task \
  "Run the notebook *adopt* cell on AI-Archive/Qwen2.5-1.5B-GGUF (commit 91cad51). Expected: 12/12 files ok."
issue "Archive the Critical batch (6 models, ~31 GB)" task \
  "Qwen3-4B-GGUF, DeepSeek-R1-Distill-Qwen-1.5B, Qwen2.5-Coder-1.5B-Instruct-GGUF, ALLaM-7B-Instruct-preview, whisper-large-v3-turbo, bge-m3. Run plan first."
issue "Hugging Face account + read token for gated models" task \
  "Needed for meta-llama/Llama-3.2-3B-Instruct, google/gemma-3-4b-it-qat-q4_0-gguf, inception42/jais-family-1p3b-chat."
issue "Scheduled update checks" enhancement "Run check-updates weekly and diff reports."
issue "Convert safetensors models to GGUF for the Mac" enhancement "Use llama.cpp convert_hf_to_gguf.py + llama-quantize; archive outputs with provenance."
issue "Build and export Docker images on the Mac (arm64)" task "scripts/docker_build_and_export.sh, then test scripts/docker_restore.sh offline."
issue "Second storage target with cross-copy verification" enhancement "External SSD mirror; compare SHA256 between copies."
issue "Dashboard background download queue" enhancement "Non-blocking downloads with live progress."
issue "Model card snapshot to PDF" enhancement "Long-term readable copy of README/model card."
issue "Pre-commit hooks" chore "ruff + gitleaks."
