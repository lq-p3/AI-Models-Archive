# Security

## Threat model

Model repositories are third-party content. The archive treats them as **untrusted data**.

| Threat | Mitigation in this project |
|---|---|
| Malicious code in a repo (`modeling_*.py`, custom pipelines) | Never imported or executed. Files are archived for the record and listed in `ARCHIVE_INFO.json → code_files_not_executed`. `trust_remote_code` is never set. |
| Pickle-based weights (`.bin`, `.pt`, `.pth`, `.ckpt`) can run code when loaded | Flagged in the catalog. Prefer `.safetensors` / `.gguf`. If you must load pickle weights, use `torch.load(..., weights_only=True)` and only on files whose SHA256 matches the official hash. |
| Tampered or corrupted files | SHA256 compared with the Hub's official LFS hash at a pinned commit; offline re-check with `sha256sum -c SHA256.txt`. |
| Repo silently changed after review | Downloads are pinned to a commit SHA; updates go to a new folder and are reported, never applied automatically. |
| Third-party re-uploads (quantizations by community accounts) | Marked in the catalog with the uploader; trust depends on the uploader, and the hash only proves the file matches *that* repo. |
| Credential leaks | Tokens are read only from environment variables / Colab Secrets. Nothing is logged or written to the archive. `.env` is git-ignored; `.env.example` holds no values. |
| Accidental data loss | No delete operations exist in the code. Duplicate detection only reports. |
| Exposed services | Docker Compose binds ports to `127.0.0.1` only. Containers run as a non-root user. |

## Using `trust_remote_code` safely (only if you decide to)

Some models (e.g. `inception42/jais-family-1p3b-chat`) need custom Python code. Before enabling it:

1. Read every `.py` file in the archived folder, looking for network calls, `subprocess`, `os.system`, `eval`/`exec` and file writes outside the cache.
2. Pin the exact commit you reviewed: `revision="<sha>"`.
3. Load from the **local archived folder** (`from_pretrained("/path/to/folder", trust_remote_code=True)`), not from the Hub, so the code cannot change under you.
4. Prefer running it inside the `transformers-cpu` container with `--network none`.

## Licenses and access

- Gated models (Llama, Gemma, Jais) require a Hugging Face account, acceptance of the
  license and a token. This project does not bypass gating and does not mirror gated
  content anywhere public.
- The license of each model is stored next to its weights. Abliterated/uncensored
  variants are kept for research and evaluation only. Their outputs are not
  safety-filtered.
- Abliterated models (see [docs/ABLITERATED_MODELS.md](docs/ABLITERATED_MODELS.md)):
  - Their refusal behaviour was removed by a third party. They can produce harmful content.
  - Abliteration can degrade reasoning and accuracy, and GGUF quantization adds further loss.
  - SHA256 integrity proves the files match the Hub. It does not prove the model is safe or correct.
  - Discovery results from unvetted publishers (`community-unverified`) are never archived automatically.
  - Every archived folder carries `ABLITERATION_NOTICE.md` with provenance, license duties and these risks.
  - Original licenses (Llama 3.1, Gemma) apply even when the derivative repo is not gated.
- Model weights, GGUF/safetensors files and Docker TARs are **never** committed to git
  (see `.gitignore`); they stay in your private Google Drive.

## Tokens

| Token | Where to put it | Scope |
|---|---|---|
| `HF_TOKEN` | Colab Secrets / local env | **Read** only |
| `GH_TOKEN` (Colab clone) | Colab Secrets | Fine-grained, read-only, this repository only |

## Reporting a problem

This is a personal project. Open a private issue in the repository or contact the
owner via [GitHub @lq-p3](https://github.com/lq-p3).
