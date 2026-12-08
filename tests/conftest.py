"""Shared fixtures: an offline fake of the Hugging Face Hub."""

from __future__ import annotations

import hashlib
import logging
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from ai_archive.config import AppConfig, DownloadConfig, StorageConfig
from ai_archive.hub_client import RepoSnapshot, RepoUnavailableError
from ai_archive.integrity_checker import RemoteFile
from ai_archive.model_registry import ModelRegistry


def git_blob(content: bytes) -> str:
    return hashlib.sha1(f"blob {len(content)}\0".encode() + content, usedforsecurity=False).hexdigest()


class FakeRepo:
    def __init__(
        self,
        repo_id: str,
        sha: str,
        files: dict[str, bytes],
        lfs_ext: Sequence[str] = (".gguf", ".safetensors"),
        license: str = "apache-2.0",
        **meta: Any,
    ) -> None:
        self.repo_id, self.sha, self.content, self.license, self.meta = repo_id, sha, files, license, meta
        self.lfs_ext = tuple(lfs_ext)

    def snapshot(self) -> RepoSnapshot:
        remote = []
        for path, data in self.content.items():
            if path.endswith(self.lfs_ext):
                remote.append(RemoteFile(path, len(data), hashlib.sha256(data).hexdigest()))
            else:
                remote.append(RemoteFile(path, len(data), None, git_blob(data)))
        return RepoSnapshot(repo_id=self.repo_id, sha=self.sha, files=remote, license=self.license, **self.meta)


class FakeBackend:
    """Implements the ``HubBackend`` protocol in memory."""

    def __init__(self, *repos: FakeRepo) -> None:
        self.repos = {r.repo_id: r for r in repos}
        self.downloads: list[list[str]] = []
        self.fail_times = 0
        self.corrupt: set[str] = set()
        self.forced: list[str] = []
        self.searches: list[str] = []
        self.extra_listing: list[str] = []  # repos that appear in search results only

    def snapshot(self, repo_id: str, revision: str | None = None) -> RepoSnapshot:
        if repo_id not in self.repos:
            raise RepoUnavailableError(f"{repo_id} not found")
        return self.repos[repo_id].snapshot()

    def download(
        self, repo_id: str, revision: str, local_dir: Path, files: Sequence[str], max_workers: int, force: bool = False
    ) -> None:
        self.forced.extend(files if force else [])
        if self.fail_times:
            self.fail_times -= 1
            raise ConnectionError("simulated network drop")
        self.downloads.append(list(files))
        repo = self.repos[repo_id]
        for name in files:
            dest = Path(local_dir) / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            data = repo.content[name]
            if name in self.corrupt:
                data = b"X" + data[1:]
            dest.write_bytes(data)

    def list_models(self, author: str, limit: int = 20, sort: str = "downloads") -> list[dict[str, Any]]:
        return [
            {"repo_id": r, "downloads": 1, "likes": 1, "pipeline_tag": None, "created_at": "", "last_modified": ""}
            for r in self.repos
            if r.startswith(author + "/")
        ][:limit]

    def search_models(self, search: str, author: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
        self.searches.append(search)
        words = [w.lower() for w in search.split()]
        hits = [r for r in [*self.repos, *self.extra_listing] if all(w in r.lower() for w in words)]
        return [
            {
                "repo_id": r,
                "downloads": 10 * (i + 1),
                "likes": 1,
                "pipeline_tag": None,
                "created_at": "",
                "last_modified": "",
            }
            for i, r in enumerate(hits)
        ][:limit]


GGUF_REPO_FILES = {
    "README.md": b"# Tiny model card\n",
    "LICENSE": b"Apache License 2.0\n",
    "model-q4_k_m.gguf": b"GGUF" + b"\x01" * 4000,
    "model-q8_0.gguf": b"GGUF" + b"\x02" * 8000,
    "modeling_custom.py": b"print('never executed')\n",
}


@pytest.fixture(autouse=True)
def _reset_logger():
    """Each test starts without handlers bound to a previous test's captured stdout."""
    yield
    logging.getLogger("ai_archive").handlers.clear()


@pytest.fixture
def gguf_repo() -> FakeRepo:
    return FakeRepo("acme/Tiny-GGUF", "a" * 40, dict(GGUF_REPO_FILES), pipeline_tag="text-generation")


@pytest.fixture
def backend(gguf_repo: FakeRepo) -> FakeBackend:
    return FakeBackend(gguf_repo)


@pytest.fixture
def config(tmp_path: Path) -> AppConfig:
    return AppConfig(
        archive_root=tmp_path / "AI-Archive",
        storage=StorageConfig(reserve_gb=0, max_download_gb=1),
        download=replace(DownloadConfig(), backoff_seconds=0, max_retries=2),
        catalog_path=Path(__file__).resolve().parents[1] / "data" / "model_catalog.yaml",
    )


@pytest.fixture
def registry(config: AppConfig) -> ModelRegistry:
    return ModelRegistry(config.registry_path)
