from pathlib import Path

import pytest

from ai_archive.storage_manager import GB, StorageManager, folder_size, human_size, plan_storage, slugify


def test_human_size_units() -> None:
    assert human_size(512) == "512 B"
    assert human_size(1536) == "1.50 KB"
    assert human_size(13.3 * GB) == "13.30 GB"


def test_slugify_repo_id() -> None:
    assert slugify("Qwen/Qwen3-4B-GGUF") == "Qwen__Qwen3-4B-GGUF"
    assert "/" not in slugify("a/b c?d")


def test_plan_allows_when_space_and_limit_ok() -> None:
    plan = plan_storage(5 * GB, 100 * GB, reserve_gb=10, max_download_gb=20)
    assert plan.ok
    assert plan.free_after_bytes == 95 * GB


def test_plan_blocks_over_limit_and_reserve() -> None:
    plan = plan_storage(25 * GB, 30 * GB, reserve_gb=10, max_download_gb=20)
    assert not plan.ok
    assert len(plan.reasons) == 2
    assert "per-run limit" in plan.reasons[0]


def test_ensure_structure_is_idempotent(config) -> None:
    manager = StorageManager(config)
    first = manager.ensure_structure()
    assert len(first) == len(config.categories) + len(config.support_dirs)
    assert manager.ensure_structure() == []


def test_model_dir_layout_keeps_revisions_apart(config) -> None:
    manager = StorageManager(config)
    a = manager.model_dir("Coding-Models", "Qwen", "Qwen/X", "1" * 40)
    b = manager.model_dir("Coding-Models", "Qwen", "Qwen/X", "2" * 40)
    assert a != b and a.parent == b.parent
    assert a.relative_to(config.archive_root).parts == ("Coding-Models", "Qwen", "Qwen__X", "1" * 12)


def test_model_dir_rejects_unknown_category(config) -> None:
    with pytest.raises(ValueError):
        StorageManager(config).model_dir("Nope", "x", "a/b", "c" * 40)


def test_folder_size(tmp_path: Path) -> None:
    (tmp_path / "a").write_bytes(b"12345")
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "b").write_bytes(b"123")
    assert folder_size(tmp_path) == 8
