# Changelog

All notable changes follow [Keep a Changelog](https://keepachangelog.com/) and
[Semantic Versioning](https://semver.org/).

## [1.1.0] — 2026-12-08

### Added
- Abliterated models engine (`ai_archive/abliterated.py`):
  - Hub discovery for Qwen, Llama, DeepSeek, Gemma, Mistral and Phi, with family classification and publisher trust tiers.
  - Live verification of commit, license, gating and size.
  - Comparison of each original with its abliterated version.
  - Full-repository archiving with every GGUF level and the safetensors weights.
  - Separate weights and GGUF repos linked to one model group.
- Verified catalog `data/abliterated_catalog.yaml`: 6 groups and 12 repositories, with the exact size of every file read from the Hugging Face API. It is rendered to `docs/ABLITERATED_CATALOG.md`.
- Approval gate: a batch downloads only after the exact size (`--approve-gb`) is approved. Storage is checked once for the whole batch and again for each repository.
- Drive layout `Abliterated-Models/<Family>/<Developer>/<repo>/<commit[:12]>/` and an `ABLITERATION_NOTICE.md` in every folder.
- Registry table `model_links` (variant → original, role, group).
- Download progress read from disk, including resumable `.incomplete` partials.
- CLI `abliterated discover|verify|compare|plan|archive|progress|versions|report`.
- Dashboard section **Abliterated Models**:
  - Search, available models, original-vs-abliterated comparison and repository sizes.
  - A full-repository download button and a progress indicator.
  - Archive status, SHA256 verification, licenses, versions and report export.
- Colab notebook cells for the abliterated workflow.
- `docs/ABLITERATED_MODELS.md`: risks, reliability limits, license duties and workflow.
- `HubBackend.search_models` and `ArchiveRequest.developer_layout`.
- 33 new tests, including a headless Streamlit test of the plan → approve → archive flow.

### Changed
- CI also checks that `docs/ABLITERATED_CATALOG.md` is in sync with the catalog.

## [1.0.0] — 2026-12-07

### Added
- Archive engine: pinned-commit downloads via `huggingface_hub`, resume/skip, retries with backoff, storage guard.
- Integrity: SHA256 vs official LFS hashes, git-blob SHA1 for small files, offline `SHA256.txt`, duplicate and partial-download detection, forced re-download of corrupted files.
- Per-model `ARCHIVE_INFO.json`, `MANIFEST.json`, `SHA256.txt`, `MODEL_INFO.md`, `REQUIREMENTS.txt`.
- `adopt` to register pre-existing folders in place.
- SQLite registry with search/sort and CSV / Excel / JSON export.
- Verified catalog of 31 models and pre-download evaluation table.
- Update checker (new commits, unavailable/renamed/gated repos, license changes) with Markdown reports.
- Streamlit dashboard (Arabic/English, RTL, dark theme).
- Docker: dashboard image, llama.cpp / Transformers CPU / Ollama runtimes, TAR export & offline restore scripts.
- Colab notebook, CLI, unit + integration tests, GitHub Actions CI.
