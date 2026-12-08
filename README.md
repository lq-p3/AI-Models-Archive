# AI Models Archive

**A comprehensive AI model archiving and management platform for discovering, downloading, preserving, verifying, and managing AI models from Hugging Face with Google Drive integration, Docker support, and an interactive dashboard.**

[![CI](https://github.com/lq-p3/AI-Models-Archive/actions/workflows/ci.yml/badge.svg)](https://github.com/lq-p3/AI-Models-Archive/actions/workflows/ci.yml) ![Python](https://img.shields.io/badge/python-3.11%2B-blue) ![Lint](https://img.shields.io/badge/lint-ruff-black) ![License](https://img.shields.io/badge/license-MIT-lightgrey)

Open-weight models get renamed, gated, re-uploaded or deleted. This project keeps a
personal, verifiable copy of the ones that matter, pinned to an exact commit, with
their license, model card, checksums and the runtime needed to use them offline.

| Dashboard — overview (English) | Dashboard — models (العربية) |
|---|---|
| ![Overview](docs/images/dashboard-overview-en.png) | ![Models](docs/images/dashboard-models-ar.png) |

<sub>Screenshots taken from the real dashboard, using a registry seeded by
`scripts/seed_screenshot_registry.py` with the existing Qwen2.5-1.5B archive (real file sizes and
official hashes) and the verified catalog. The free-space figure comes from the test machine.</sub>

---

## Features

- **Discovery & evaluation**: a curated catalog of 31 verified repositories (Qwen, DeepSeek, Llama, Mistral, Gemma, Phi, Falcon, SmolLM, ALLaM, Jais, Whisper, BGE …) with license, gating, parameters, Mac M2 fit, priority and risks. Live refresh detects renames, license changes and new commits.
- **Pinned, resumable downloads**: via the official `huggingface_hub`. Every download is pinned to a commit SHA. Partial files resume, complete files are skipped, and network/429/5xx errors are retried with exponential backoff.
- **Storage guard**: free space, a safety reserve and a per-run size limit are checked **before** any download.
- **Integrity**: SHA256 for every file, compared with the Hub's official LFS SHA256, plus git-blob SHA1 checks for small files. The system also detects missing, partial and corrupted files and duplicates, and supports offline re-verification with `sha256sum -c`.
- **Self-describing archive**: each model folder contains `ARCHIVE_INFO.json`, `MANIFEST.json`, `SHA256.txt`, `MODEL_INFO.md` and `REQUIREMENTS.txt` (only when the info is reliable), plus the original `LICENSE` and `README.md`.
- **Central registry**: SQLite, searchable and sortable, with export to CSV, Excel and JSON.
- **Dashboard**: built with Streamlit, in Arabic and English with RTL support and a dark theme. It shows metrics and charts, offers search and filters, can plan and archive a model, re-verify files and find duplicates, and lists errors and reports.
- **Update monitor**: shows which models have newer commits, which repos are gone, gated or renamed, and which licenses changed. **Old versions are never replaced.**
- **Docker runtimes**: llama.cpp server, Transformers CPU and Ollama, exported as TAR with checksums and offline restore instructions for ARM64 and AMD64.
- **Abliterated models**: discovery on the Hub for Qwen, Llama, DeepSeek, Gemma, Mistral and Phi, with publisher trust tiers. A verified catalog of 6 model groups and 12 repositories (471.3 GB in total) links each abliterated weights repo and its separate GGUF repo to the original model. Each **complete repository** is archived, with every quantization level, pinned to a verified commit. Downloads start only after you approve the exact size. A dedicated dashboard section covers comparison, licenses, progress, versions and reports. See [docs/ABLITERATED_MODELS.md](docs/ABLITERATED_MODELS.md).
- **Safety by default**: repository code is never executed, `trust_remote_code` is never used, nothing is deleted, and gated repositories are never bypassed.

## Architecture

```mermaid
flowchart LR
    subgraph Interfaces
        NB[Colab Notebook]
        CLI[CLI<br/>python -m ai_archive]
        DB[Streamlit Dashboard]
    end
    subgraph Core[ai_archive package]
        DISC[model_discovery]
        AM[archive_manager]
        SM[storage_manager]
        IC[integrity_checker]
        REG[model_registry]
        UC[update_checker]
        AB[abliterated]
        HC[hub_client]
    end
    HF[(Hugging Face Hub)]
    GD[(Google Drive<br/>AI-Archive/)]
    SQL[(SQLite registry)]

    NB & CLI & DB --> AM & DISC & UC & REG & AB
    AB --> AM & HC & REG
    AM --> SM & IC & REG & HC
    DISC --> HC
    UC --> HC & REG
    HC <--> HF
    AM --> GD
    REG --> SQL
    SQL -.stored in.-> GD
```

### Archive pipeline

```mermaid
sequenceDiagram
    participant U as You
    participant AM as ArchiveManager
    participant HUB as Hugging Face Hub
    participant FS as Google Drive
    participant R as Registry
    U->>AM: archive(repo, category, patterns)
    AM->>HUB: model_info(files_metadata) → commit SHA, sizes, sha256
    AM->>AM: select files, skip already-present
    AM->>FS: check free space / reserve / limit
    alt blocked
        AM-->>U: Storage check failed (nothing downloaded)
    else ok
        AM->>HUB: snapshot_download(revision=SHA) with retries
        HUB-->>FS: files (resumable)
        AM->>FS: SHA256 vs official hashes
        AM->>FS: ARCHIVE_INFO / MANIFEST / SHA256 / MODEL_INFO
        AM->>R: upsert(model, files, status)
        AM-->>U: complete | corrupted
    end
```

Storage layout (each revision gets its own folder):

```
AI-Archive/
├── Original-Models/Qwen/Qwen__Qwen3-4B-GGUF/bc640142c66e/   ← <Category>/<Family>/<owner__repo>/<commit>
│   ├── Qwen3-4B-Q4_K_M.gguf  README.md  LICENSE …
│   ├── ARCHIVE_INFO.json  MANIFEST.json  SHA256.txt  MODEL_INFO.md  REQUIREMENTS.txt
├── Coding-Models/  Reasoning-Models/  Arabic-Models/  …   (10 categories)
├── Docker-Images/  Runtime-Environments/  Documentation/
├── Model-Registry/registry.db (+ .csv .xlsx .json exports)
├── Reports/  Logs/archive.jsonl  Scripts/
```

More detail: [ARCHITECTURE.md](ARCHITECTURE.md).

## Quick start

### Google Colab (recommended for downloads)

1. Open `notebooks/AI_Models_Archive.ipynb` in Colab.
2. Run the cells in order: mount Drive → install → inspect → init → evaluate → adopt the existing Qwen archive → plan → archive.

### Local (macOS / Linux)

```bash
git clone https://github.com/lq-p3/AI-Models-Archive.git
cd AI-Models-Archive
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
export AIA_ARCHIVE_ROOT="$HOME/AI-Archive"      # or your synced Google Drive folder

python -m ai_archive init
python -m ai_archive discover                     # writes Reports/model_evaluation.xlsx
python -m ai_archive plan Qwen/Qwen3-4B-GGUF --category Original-Models --family Qwen --include "*Q4_K_M.gguf"
python -m ai_archive archive Qwen/Qwen3-4B-GGUF --category Original-Models --family Qwen --include "*Q4_K_M.gguf"
streamlit run dashboard.py
```

### CLI reference

| Command | What it does |
|---|---|
| `init` | Create missing folders (never deletes) |
| `plan <repo> …` | Show the commit, the files, the sizes and the storage decision. **Nothing is downloaded.** |
| `archive <repo> …` | Plan, then download, verify, document and register the model (asks for confirmation; `--yes` skips the prompt) |
| `adopt <repo> … --path DIR` | Register and verify an existing folder in place |
| `verify [repo]` | Re-hash archived models offline |
| `duplicates` | Find identical large files |
| `discover [--refresh] [--new]` | Evaluation table, plus an optional live refresh and new repos from tracked authors |
| `check-updates` | Compare archived revisions with the Hub and write a report |
| `export` | Export the registry to CSV, Excel and JSON |
| `status` | Show disk and registry summary |
| `abliterated discover\|verify\|compare\|plan\|archive\|progress\|versions\|report` | Abliterated models: Hub search, live verification, original-vs-abliterated comparison, full-repository archiving (`archive` requires `--approve-gb <size from plan>`), progress read from disk, archived versions, CSV/Excel/JSON/Markdown report |

Common options: `--revision <sha|tag>`, `--include <glob…>`, `--exclude <glob…>`, `--priority`, `--force` (allows exceeding the per-run limit only, never the free-space reserve).

## Current archive state

| Model | Revision | Files | Size | State |
|---|---|---|---|---|
| Qwen/Qwen2.5-1.5B-Instruct-GGUF | `91cad51` | 12/12, byte-exact vs Hub | 13.3 GB | Present in Drive. Run `adopt` in Colab to SHA256-verify and register it |

The target catalog (31 models, ≈154 GB if everything is archived) is in [docs/MODEL_CATALOG.md](docs/MODEL_CATALOG.md).
Suggested first batch: the 6 remaining **Critical** models, about **31 GB**.

Abliterated catalog: 12 repositories, **471.3 GB** for the complete repositories. **Nothing from it has been downloaded
yet.** Each batch is planned, then approved by size, then archived in Colab
([docs/ABLITERATED_CATALOG.md](docs/ABLITERATED_CATALOG.md)).

## Docker

```bash
ARCHIVE_DIR="$HOME/AI-Archive" docker compose up dashboard          # http://127.0.0.1:8501
ARCHIVE_DIR="$HOME/AI-Archive" GGUF_PATH="<path>.gguf" docker compose --profile llm up llamacpp
scripts/docker_build_and_export.sh "$HOME/AI-Archive"               # TAR + SHA256 + digests
scripts/docker_restore.sh "$HOME/AI-Archive/Docker-Images/<folder>" # offline restore
```

See [docs/DOCKER_RESTORE.md](docs/DOCKER_RESTORE.md) for ARM64/AMD64 notes and offline runs.
Colab cannot run a Docker daemon, so the image build runs on your Mac.

## Development

```bash
pytest                       # unit + integration tests (offline, fake Hub)
AIA_NETWORK_TESTS=1 pytest   # also runs a tiny real download from the Hub
ruff check . && ruff format --check . && mypy ai_archive
```

CI runs lint, type checks and tests on Python 3.11 and 3.12 for every push and PR.

## Documentation

- [USER_GUIDE.md](USER_GUIDE.md): step-by-step guide in Arabic covering every library, function and parameter
- [ARCHITECTURE.md](ARCHITECTURE.md): design, modules, data model and design decisions
- [SECURITY.md](SECURITY.md): threat model and safe handling of model files
- [docs/MODEL_CATALOG.md](docs/MODEL_CATALOG.md): the evaluated model list
- [docs/ABLITERATED_MODELS.md](docs/ABLITERATED_MODELS.md): abliterated models: risks, licenses, layout, workflow (Arabic)
- [docs/ABLITERATED_CATALOG.md](docs/ABLITERATED_CATALOG.md): verified abliterated repositories with exact sizes
- [CHANGELOG.md](CHANGELOG.md)

## License & attribution

The project code is released under the [MIT License](LICENSE). Each archived model
keeps **its own license** (Apache-2.0, MIT, Llama 3.2, Gemma Terms, Qwen Research,
TII Falcon …), which is stored next to its weights and governs any use of them.
Abliterated derivatives are published by third parties (huihui-ai, mlabonne, failspy, mradermacher). The original model's
license and terms still apply to them, and they are kept for research and evaluation only.
Built on [`huggingface_hub`](https://github.com/huggingface/huggingface_hub) (Apache-2.0),
[Streamlit](https://github.com/streamlit/streamlit) (Apache-2.0), pandas (BSD-3), Plotly (MIT) and PyYAML (MIT).

## Author

**Ali Abdullah Alqahtani**, AI & Software Engineer
[GitHub @lq-p3](https://github.com/lq-p3) · [LinkedIn](https://www.linkedin.com/in/ali-alqhtani-2a8297333)
