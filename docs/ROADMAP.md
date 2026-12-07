# Roadmap — planned GitHub issues

Create these as issues once the repository exists (`scripts/create_issues.sh` does it with `gh`).

| # | Title | Labels |
|---|---|---|
| 1 | Run `adopt` on the existing Qwen2.5-1.5B archive in Colab and commit the verification report | task |
| 2 | Archive the Critical batch (6 models, ≈31 GB) | task |
| 3 | Create a Hugging Face account + read token for gated models (Llama 3.2, Gemma 3, Jais) | task |
| 4 | Scheduled update check (cron on Mac / Colab scheduled run) with report diff | enhancement |
| 5 | Convert archived safetensors models to GGUF for the Mac (llama.cpp `convert_hf_to_gguf.py`) | enhancement |
| 6 | Build and export Docker runtime images on the Mac (arm64), test offline restore | task |
| 7 | Second storage target (external SSD) with sync + cross-copy hash comparison | enhancement |
| 8 | Dashboard: background download queue with live progress instead of blocking the page | enhancement |
| 9 | Model card snapshot to PDF for long-term readability | enhancement |
| 10 | Pre-commit hooks (ruff, gitleaks) | chore |
