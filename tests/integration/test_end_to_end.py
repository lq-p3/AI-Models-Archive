"""End-to-end flows across modules, using the offline fake Hub and the real CLI."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

from ai_archive.archive_manager import ArchiveManager, ArchiveRequest
from ai_archive.cli import main
from ai_archive.integrity_checker import checks_from_sha256_file
from ai_archive.model_registry import ModelRegistry

ROOT = Path(__file__).resolve().parents[2]


def test_adopt_existing_folder_in_place(config, backend, registry, gguf_repo) -> None:
    """Mirrors adopting the Qwen2.5-1.5B folder that was downloaded before this system."""
    legacy = config.archive_root / "Qwen2.5-1.5B-GGUF"
    legacy.mkdir(parents=True)
    for name, data in gguf_repo.content.items():
        (legacy / name).write_bytes(data)
    (legacy / ".cache" / "huggingface").mkdir(parents=True)

    result = ArchiveManager(config, backend, registry).adopt(
        ArchiveRequest("acme/Tiny-GGUF", "Original-Models", "Acme"), legacy
    )
    assert result.healthy and backend.downloads == []
    assert result.plan.target_dir == legacy and (legacy / "SHA256.txt").exists()
    assert all(c.status.value == "ok" for c in checks_from_sha256_file(legacy))


def test_full_pipeline_then_offline_sha256sum(config, backend, registry) -> None:
    result = ArchiveManager(config, backend, registry).archive(
        ArchiveRequest("acme/Tiny-GGUF", "Original-Models", "Acme", allow_patterns=["*q8_0.gguf"])
    )
    proc = subprocess.run(["sha256sum", "-c", "SHA256.txt"], cwd=result.plan.target_dir, capture_output=True, text=True)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    paths = registry.export(config.archive_root / "Model-Registry")
    assert all(p.exists() for p in paths.values())


def test_cli_init_export_status_discover(tmp_path, monkeypatch, capsys) -> None:
    monkeypatch.setenv("AIA_ARCHIVE_ROOT", str(tmp_path / "AI-Archive"))
    cfg = str(ROOT / "config.yaml")
    assert main(["--config", cfg, "init"]) == 0
    assert (tmp_path / "AI-Archive" / "Model-Registry" / "registry.db").exists()
    assert main(["--config", cfg, "discover"]) == 0
    assert (tmp_path / "AI-Archive" / "Reports" / "model_evaluation.xlsx").exists()
    assert main(["--config", cfg, "export"]) == 0
    assert main(["--config", cfg, "status"]) == 0
    assert main(["--config", cfg, "duplicates"]) == 0
    assert "Models  : 0 archived/registered, 0 planned" in capsys.readouterr().out


def test_module_entrypoint_help() -> None:
    proc = subprocess.run([sys.executable, "-m", "ai_archive", "--help"], cwd=ROOT, capture_output=True, text=True)
    assert proc.returncode == 0 and "check-updates" in proc.stdout


@pytest.mark.network
@pytest.mark.skipif(not os.environ.get("AIA_NETWORK_TESTS"), reason="set AIA_NETWORK_TESTS=1 to hit the real Hub")
def test_real_hub_tiny_download(config) -> None:
    """Real download of a ~1 KB file set from the live Hub (opt-in)."""
    from ai_archive.hub_client import HfHubBackend

    manager = ArchiveManager(config, HfHubBackend(), ModelRegistry(config.registry_path))
    result = manager.archive(
        ArchiveRequest(
            "sentence-transformers/all-MiniLM-L6-v2",
            "Embedding-Models",
            "MiniLM",
            allow_patterns=["config.json"],
            ignore_patterns=["*.md", "tokenizer*", "vocab*"],
        )
    )
    assert result.healthy
