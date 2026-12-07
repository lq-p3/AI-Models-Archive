import json

import pytest

from ai_archive.archive_manager import ArchiveManager, ArchiveRequest, select_files
from ai_archive.hub_client import RepoUnavailableError, is_retryable, with_retries
from ai_archive.integrity_checker import RemoteFile

ALWAYS = ("README.md", "LICENSE*")


def files(*names: str) -> list[RemoteFile]:
    return [RemoteFile(n, 1) for n in names]


def test_select_whole_repo_when_no_patterns() -> None:
    assert len(select_files(files("a.gguf", "b.gguf", "README.md"), [], [], ALWAYS)) == 3


def test_select_patterns_keep_docs_and_honour_ignore() -> None:
    chosen = select_files(
        files("m-q4_k_m.gguf", "m-q8_0.gguf", "README.md", "LICENSE"), ["*q4_k_m.gguf"], ["LICENSE"], ALWAYS
    )
    assert [f.path for f in chosen] == ["m-q4_k_m.gguf", "README.md"]


def request(**kw) -> ArchiveRequest:
    base = {"repo_id": "acme/Tiny-GGUF", "category": "Original-Models", "family": "Acme"}
    base.update(kw)
    return ArchiveRequest(**base)


def test_plan_downloads_nothing(config, backend, registry) -> None:
    plan = ArchiveManager(config, backend, registry).plan(request(allow_patterns=["*q4_k_m.gguf"]))
    assert backend.downloads == []
    assert {f.path for f in plan.selected} == {"model-q4_k_m.gguf", "README.md", "LICENSE"}
    assert any("Python code" in w for w in plan.warnings)
    assert plan.storage.ok


def test_archive_pins_revision_writes_documents_and_registers(config, backend, registry) -> None:
    result = ArchiveManager(config, backend, registry).archive(request(allow_patterns=["*q4_k_m.gguf"]))
    target = result.plan.target_dir
    assert result.status == "complete" and result.healthy
    assert target.name == "a" * 12
    for doc in ("ARCHIVE_INFO.json", "SHA256.txt", "MODEL_INFO.md", "MANIFEST.json", "REQUIREMENTS.txt"):
        assert (target / doc).exists(), doc
    info = json.loads((target / "ARCHIVE_INFO.json").read_text())
    assert info["revision"] == "a" * 40 and info["license"] == "apache-2.0"
    assert info["code_files_not_executed"] == ["modeling_custom.py"]
    assert not (target / "modeling_custom.py").exists()  # not selected => not downloaded
    rec = registry.find("acme/Tiny-GGUF")[0]
    assert rec.status == "complete" and rec.file_count == 3


def test_second_run_skips_existing_files(config, backend, registry) -> None:
    manager = ArchiveManager(config, backend, registry)
    manager.archive(request())
    plan = manager.plan(request())
    assert plan.to_download == []
    manager.archive(request())
    assert len(backend.downloads) == 1


def test_corrupted_download_is_flagged(config, backend, registry) -> None:
    backend.corrupt.add("model-q8_0.gguf")
    result = ArchiveManager(config, backend, registry).archive(request())
    assert result.status == "corrupted" and not result.healthy
    assert registry.find("acme/Tiny-GGUF")[0].status == "corrupted"


def test_same_size_corruption_is_redownloaded_with_force(config, backend, registry) -> None:
    backend.corrupt.add("model-q8_0.gguf")  # same size, wrong bytes
    manager = ArchiveManager(config, backend, registry)
    assert manager.archive(request()).status == "corrupted"
    backend.corrupt.clear()
    plan = manager.plan(request())
    assert [f.path for f in plan.corrupted] == ["model-q8_0.gguf"]
    result = manager.archive(request())
    assert result.status == "complete" and backend.forced == ["model-q8_0.gguf"]


def test_retry_recovers_from_network_drop(config, backend, registry) -> None:
    backend.fail_times = 1
    result = ArchiveManager(config, backend, registry).archive(request())
    assert result.healthy


def test_storage_limit_blocks_download(config, backend, registry) -> None:
    from dataclasses import replace

    from ai_archive.config import StorageConfig

    tight = replace(config, storage=StorageConfig(reserve_gb=0, max_download_gb=0.000001))
    with pytest.raises(RuntimeError, match="per-run limit"):
        ArchiveManager(tight, backend, registry).archive(request())
    assert backend.downloads == []


def test_missing_repo_is_not_retried(config, backend, registry) -> None:
    with pytest.raises(RepoUnavailableError):
        ArchiveManager(config, backend, registry).plan(request(repo_id="acme/deleted"))


def test_reverify_detects_later_corruption(config, backend, registry) -> None:
    manager = ArchiveManager(config, backend, registry)
    result = manager.archive(request())
    (result.plan.target_dir / "model-q8_0.gguf").write_bytes(b"tampered")
    checks = manager.reverify(result.model_id)
    assert any(c.status.value == "size_mismatch" for c in checks)
    assert registry.get(result.model_id).status == "corrupted"


def test_with_retries_gives_up_on_non_retryable() -> None:
    calls = []

    def boom() -> None:
        calls.append(1)
        raise ValueError("bad input")

    with pytest.raises(ValueError):
        with_retries(boom, retries=3, backoff_seconds=0, sleep=lambda s: None)
    assert len(calls) == 1
    assert is_retryable(ConnectionError("x")) and is_retryable(TimeoutError("x"))
