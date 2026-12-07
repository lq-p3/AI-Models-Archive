import json

import pandas as pd
import pytest

from ai_archive.integrity_checker import FileCheck, FileStatus
from ai_archive.model_registry import ModelRecord, ModelRegistry


def record(repo: str = "Qwen/A", rev: str = "1" * 40, **kw) -> ModelRecord:
    base = {"category": "Original-Models", "family": "Qwen", "path": "/x", "size_bytes": 100, "status": "complete"}
    base.update(kw)
    return ModelRecord(repo_id=repo, revision=rev, **base)


def test_upsert_is_idempotent(registry: ModelRegistry) -> None:
    first = registry.upsert(record())
    second = registry.upsert(record(size_bytes=200))
    assert first == second
    assert registry.get(first).size_bytes == 200


def test_two_revisions_are_two_records(registry: ModelRegistry) -> None:
    registry.upsert(record(rev="1" * 40))
    registry.upsert(record(rev="2" * 40))
    assert len(registry.find("Qwen/A")) == 2


def test_search_filter_and_sort(registry: ModelRegistry) -> None:
    registry.upsert(record("Qwen/Small", size_bytes=10))
    registry.upsert(record("BAAI/bge-m3", category="Embedding-Models", family="BGE", size_bytes=50))
    assert [r.repo_id for r in registry.search(text="bge")] == ["BAAI/bge-m3"]
    assert [r.repo_id for r in registry.search(category="Original-Models")] == ["Qwen/Small"]
    by_size = registry.search(sort_by="size_bytes", descending=False)
    assert [r.size_bytes for r in by_size] == [10, 50]


def test_rejects_invalid_sort_and_status(registry: ModelRegistry) -> None:
    with pytest.raises(ValueError):
        registry.search(sort_by="id; DROP TABLE models")
    with pytest.raises(ValueError):
        registry.upsert(record(status="weird"))
    with pytest.raises(ValueError):
        registry.update_fields(1, revision="x")


def test_files_and_stats(registry: ModelRegistry) -> None:
    model_id = registry.upsert(record())
    registry.set_files(model_id, [FileCheck("a.gguf", FileStatus.OK, 5, 5, "h", "h")])
    assert registry.files(model_id)[0]["status"] == "ok"
    stats = registry.stats()
    assert stats["count"] == 1 and stats["by_category"]["Original-Models"]["bytes"] == 100


def test_export_all_formats(registry: ModelRegistry, tmp_path) -> None:
    registry.upsert(record())
    paths = registry.export(tmp_path)
    assert pd.read_csv(paths["csv"]).loc[0, "repo_id"] == "Qwen/A"
    assert set(pd.ExcelFile(paths["xlsx"]).sheet_names) == {"models", "files"}
    assert json.loads(paths["json"].read_text())["models"][0]["repo_id"] == "Qwen/A"
