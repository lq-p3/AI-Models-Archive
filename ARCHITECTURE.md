# Architecture

## Goals and constraints

| Goal | Consequence in the design |
|---|---|
| Reproducible copies | Every download is pinned to a commit SHA; one folder per revision |
| Verifiable years later | Official hashes stored in `MANIFEST.json`, `SHA256.txt` works with `sha256sum -c` offline |
| Never lose data | No code path deletes files; updates create new folders |
| Colab + Drive + Mac 8 GB | Pure Python, SQLite, no server; Docker only for optional local runtimes |
| Safe with untrusted repos | Repo code is never imported; pickle formats flagged; gated repos not bypassed |
| Testable offline | Network isolated behind the `HubBackend` protocol; tests use an in-memory fake |

## Modules

```mermaid
classDiagram
    class HubBackend {
        <<Protocol>>
        snapshot(repo_id, revision) RepoSnapshot
        download(repo_id, revision, local_dir, files, max_workers)
        list_models(author, limit, sort)
        search_models(search, author, limit)
    }
    class HfHubBackend
    class ArchiveManager {
        plan(request) ArchivePlan
        archive(request, force) ArchiveResult
        adopt(request, dir) ArchiveResult
        reverify(model_id) FileCheck[]
    }
    class StorageManager {
        ensure_structure()
        model_dir(category, family, repo, rev)
        plan(required_bytes) StoragePlan
    }
    class ModelRegistry {
        upsert(record) int
        search(text, category, status, sort_by)
        set_files(model_id, checks)
        export(dir)
    }
    class AbliteratedArchiver {
        plan(selection, latest) BatchPlan
        archive(batch, approved_gb, progress) ItemResult[]
    }
    HubBackend <|.. HfHubBackend
    AbliteratedArchiver --> ArchiveManager
    AbliteratedArchiver --> ModelRegistry
    ArchiveManager --> HubBackend
    ArchiveManager --> StorageManager
    ArchiveManager --> ModelRegistry
    ArchiveManager ..> integrity_checker
```

| Module | Responsibility (single) |
|---|---|
| `config.py` | Load `config.yaml` + `AIA_*` env overrides into frozen dataclasses |
| `logging_setup.py` | Console + JSON Lines logging; read back events for the dashboard |
| `hub_client.py` | The only module that imports `huggingface_hub`; retries with exponential backoff |
| `storage_manager.py` | Folder layout, free-space and size-limit decisions |
| `integrity_checker.py` | SHA256 / git-blob SHA1, file checks, duplicates, incomplete downloads |
| `archive_manager.py` | Orchestrates plan → download → verify → document → register |
| `model_registry.py` | SQLite schema, CRUD, search, stats, CSV/Excel/JSON export |
| `model_discovery.py` | Catalog loading, live refresh, new-model discovery, evaluation table |
| `abliterated.py` | Abliterated models: family/publisher classification, verified catalog, Hub discovery, live verification, approval-gated batch archiving of whole repos, progress from disk, versions, reports |
| `update_checker.py` | Detect new commits, unavailable/renamed/gated repos, license changes |
| `cli.py` | `argparse` front-end |
| `dashboard.py` | Streamlit UI (AR/EN, dark) |

SOLID in practice: modules depend on the `HubBackend` abstraction rather than on
`huggingface_hub` (DIP); each module has one reason to change (SRP); new backends
(e.g. a mirror or ModelScope) plug in without touching the engine (OCP).

## Data model (SQLite)

```mermaid
erDiagram
    models ||--o{ files : contains
    models {
        int id PK
        text repo_id
        text revision "commit SHA, UNIQUE(repo_id, revision)"
        text category
        text family
        text path
        text license
        int size_bytes
        text status "planned|registered|downloading|complete|failed|corrupted|unavailable"
        text integrity "JSON counts"
        text archived_at
    }
    files {
        int model_id FK
        text path
        int size_bytes
        text sha256
        text expected_sha256
        text status "ok|unverified|missing|size_mismatch|hash_mismatch"
    }
    events {
        int id PK
        text ts
        text repo_id
        text kind
        text message
    }
    model_links {
        text variant_repo PK "abliterated weights or GGUF repo"
        text original_repo "the original model"
        text group_id
        text role "weights|gguf"
        text family
        text linked_at
    }
```

## Key decisions

1. **`snapshot_download(local_dir=…)` with explicit file list.** This gives real files on
   Drive (no symlinked cache) and resumable transfers. It also skips completed files. The metadata
   that makes resume possible lives in `<model>/.cache/huggingface/`, which is excluded from hashing.
2. **Verification uses the Hub's own hashes.** LFS files carry `lfs.sha256`. Small files are
   verified by recomputing the git blob SHA1, which equals the Hub's `blob_id`. Nothing is
   "verified" against a hash we computed ourselves on the first pass.
3. **Planned vs archived.** The catalog is advisory. Nothing is downloaded without `plan`
   and an explicit confirmation (`--yes` or notebook `CONFIRM = True`).
4. **Adopt, don't move.** The pre-existing `AI-Archive/Qwen2.5-1.5B-GGUF` folder is registered
   in place. Moving 13 GB on Drive gains nothing and risks data, so a move would only happen
   on your instruction.
5. **Docker is optional and local.** Colab has no Docker daemon. The scripts build and export
   images on the Mac and record image IDs, digests and TAR checksums.

## Error handling

| Failure | Handling |
|---|---|
| Timeout / connection reset / 429 / 5xx | Retry with exponential backoff (10 s, 20 s, 40 s …, max 10 min) |
| Repo deleted / private / revision gone | `RepoUnavailableError` → no retry; update report marks `unavailable` |
| Gated repo | `GatedRepoAccessError` → clear instructions, no bypass |
| Storage insufficient / over limit | Raised **before** any byte is downloaded |
| Interrupted download | Registry stays `downloading`; re-running resumes |
| Corruption | Status `corrupted` + per-file detail in registry and `MANIFEST.json` |

## Abliterated models

`ai_archive/abliterated.py` reuses `ArchiveManager` unchanged for each repository. It adds four things:

1. **Whole repositories.** Requests carry no `allow_patterns`, so every GGUF level, the safetensors shards, the
   tokenizer, the configs, the card and the license are archived.
2. **Developer layout.** `StorageManager.model_dir(..., developer_layout=True)` →
   `Abliterated-Models/<Family>/<Developer>/<repo>/<commit[:12]>`.
3. **One storage decision and an explicit approval per batch.** `BatchPlan.approval_gb` is the exact download size,
   rounded up to 0.01 GB. `archive()` raises `ApprovalRequired` unless the user passes that figure or more. The
   approval replaces the per-run size limit. Free space and the reserve are still enforced, first for the batch and
   then for each repo.
4. **Provenance.** Each folder gets `ABLITERATION_NOTICE.md`. The registry gets a `model_links` row
   (variant → original, role, group). Weights and GGUF repos are separate repos linked to one group.

The catalog is pinned to verified commits, so the approved sizes are the sizes that get downloaded. Use `latest=True`
to archive the current `main` instead, into a new revision folder. Progress is computed from disk: completed files of
the right size plus `huggingface_hub`'s `.incomplete` partials. It survives a Colab disconnect.
