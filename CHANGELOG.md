# Changelog

All notable changes follow [Keep a Changelog](https://keepachangelog.com/) and
[Semantic Versioning](https://semver.org/).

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
