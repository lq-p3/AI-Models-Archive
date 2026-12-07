"""Build the registry used for the README screenshots.

It contains only real, verified metadata:
* the catalog (data/model_catalog.yaml) as ``planned`` entries;
* the existing Qwen/Qwen2.5-1.5B-Instruct-GGUF archive as ``registered``, with
  the file names and byte sizes observed in Google Drive on 2026-12-07 and the
  official LFS SHA256 values published by the Hub at commit 91cad51.
  It is ``registered`` (not ``complete``) because this system has not re-hashed
  the 13.3 GB on Drive yet — run ``python -m ai_archive adopt ...`` in Colab.

Usage: python scripts/seed_screenshot_registry.py <archive_root>
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ai_archive.integrity_checker import FileCheck, FileStatus  # noqa: E402
from ai_archive.model_discovery import load_catalog  # noqa: E402
from ai_archive.model_registry import ModelRecord, ModelRegistry  # noqa: E402

QWEN_REV = "91cad51170dc346986eccefdc2dd33a9da36ead9"
QWEN_FILES = {  # name: (bytes in Drive == bytes on Hub, official sha256 or None)
    ".gitattributes": (1561, None),
    "LICENSE": (11343, None),
    "README.md": (4856, None),
    "qwen2.5-1.5b-instruct-fp16.gguf": (3560416288, "fc89e330deb3fd8fa560f1c0f35a1e2b8da96d59e13445559ed190307a6f5649"),
    "qwen2.5-1.5b-instruct-q2_k.gguf": (752880160, "5ede348e91ce1e7a330926ec5b202c27b864d065149dc463257fde1f98865b3a"),
    "qwen2.5-1.5b-instruct-q3_k_m.gguf": (
        924455968,
        "58cb5c05ecef48e82961f1a2be6544145ea26136f69dddda4bbbd092f0e4b993",
    ),
    "qwen2.5-1.5b-instruct-q4_0.gguf": (1066227232, "dcd819ff094852c38faba6873d8ff0c9d51eadb2844539e52042ae5d647bbfdb"),
    "qwen2.5-1.5b-instruct-q4_k_m.gguf": (
        1117320736,
        "6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e",
    ),
    "qwen2.5-1.5b-instruct-q5_0.gguf": (1259173408, "a579334a7b19838b19f7855252b6bc08b012b46e338cf1494a88e77509cfe4d9"),
    "qwen2.5-1.5b-instruct-q5_k_m.gguf": (
        1285494304,
        "b46661073c18e5b56a41fa320975f866a00def1ff08feef4718e013258896f8c",
    ),
    "qwen2.5-1.5b-instruct-q6_k.gguf": (1464178720, "e16d94f3b1eb243f6f6be9eee51090ef5dfd741324394fd5b6e0e425c33df5c7"),
    "qwen2.5-1.5b-instruct-q8_0.gguf": (1894532128, "d7efb072e7724d25048a4fda0a3e10b04bdef5d06b1403a1c93bd9f1240a63c8"),
}


def main(archive_root: Path) -> None:
    registry = ModelRegistry(archive_root / "Model-Registry" / "registry.db")
    for entry in load_catalog(ROOT / "data" / "model_catalog.yaml"):
        if entry.repo_id == "Qwen/Qwen2.5-1.5B-Instruct-GGUF":
            continue
        registry.upsert(
            ModelRecord(
                repo_id=entry.repo_id,
                revision=entry.revision_checked,
                category=entry.category,
                family=entry.family,
                path="(not downloaded)",
                license=entry.license.split()[0],
                status="planned",
                priority=entry.priority,
                gated=str(entry.gated) if entry.gated else None,
                source_url=entry.url,
                notes=entry.reason,
            )
        )
    qwen_id = registry.upsert(
        ModelRecord(
            repo_id="Qwen/Qwen2.5-1.5B-Instruct-GGUF",
            revision=QWEN_REV,
            category="Original-Models",
            family="Qwen",
            path="/content/drive/MyDrive/AI-Archive/Qwen2.5-1.5B-GGUF",
            license="apache-2.0",
            pipeline_tag="text-generation",
            size_bytes=sum(s for s, _ in QWEN_FILES.values()),
            file_count=len(QWEN_FILES),
            status="registered",
            priority="Critical",
            source_url="https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF",
            archived_at="2026-12-07T16:26:27+00:00",
            notes="Sizes match the Hub exactly; SHA256 re-check pending (run adopt in Colab).",
        )
    )
    registry.set_files(
        qwen_id,
        [FileCheck(n, FileStatus.UNVERIFIED, s, s, None, h, "size matches Hub") for n, (s, h) in QWEN_FILES.items()],
    )
    registry.log_event(
        "registered", "existing Drive folder found (12/12 files, sizes match)", "Qwen/Qwen2.5-1.5B-Instruct-GGUF"
    )
    print(f"Seeded {registry.db_path}")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
