"""Thin wrapper around ``huggingface_hub``.

Everything that touches the network goes through ``HubClient``. The rest of the
code depends only on the ``HubBackend`` protocol, so tests can inject a fake
backend and run offline (Dependency Inversion).
"""

from __future__ import annotations

import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol, TypeVar

from .integrity_checker import RemoteFile
from .logging_setup import get_logger

T = TypeVar("T")


class RepoUnavailableError(RuntimeError):
    """Repository deleted, renamed, private, or disabled."""


class GatedRepoAccessError(RuntimeError):
    """The repository requires accepting a license with a logged-in account."""


@dataclass
class RepoSnapshot:
    """Metadata of a repository pinned to one commit."""

    repo_id: str
    sha: str
    files: list[RemoteFile]
    license: str | None = None
    gated: str | None = None
    pipeline_tag: str | None = None
    library_name: str | None = None
    base_model: str | None = None
    parameters: int | None = None
    downloads: int | None = None
    likes: int | None = None
    created_at: str | None = None
    last_modified: str | None = None
    tags: list[str] = field(default_factory=list)

    @property
    def url(self) -> str:
        return f"https://huggingface.co/{self.repo_id}"

    @property
    def code_files(self) -> list[str]:
        """Python files shipped with the repo (would need ``trust_remote_code``)."""
        return [f.path for f in self.files if f.path.endswith(".py")]

    @property
    def total_bytes(self) -> int:
        return sum(f.size or 0 for f in self.files)


class HubBackend(Protocol):
    def snapshot(self, repo_id: str, revision: str | None = None) -> RepoSnapshot: ...

    def download(
        self,
        repo_id: str,
        revision: str,
        local_dir: Path,
        files: Sequence[str],
        max_workers: int,
        force: bool = False,
    ) -> None: ...

    def list_models(self, author: str, limit: int, sort: str) -> list[dict[str, Any]]: ...

    def search_models(self, search: str, author: str | None, limit: int) -> list[dict[str, Any]]: ...


def _first(value: Any) -> Any:
    if isinstance(value, list):
        return value[0] if value else None
    return value


def _license_from(info: Any) -> str | None:
    card = getattr(info, "card_data", None) or getattr(info, "cardData", None)
    if card is not None:
        lic = card.get("license") if hasattr(card, "get") else getattr(card, "license", None)
        if lic:
            return str(_first(lic))
    for tag in getattr(info, "tags", None) or []:
        if tag.startswith("license:"):
            return tag.split(":", 1)[1]
    return None


class HfHubBackend:
    """Real backend using the official ``huggingface_hub`` library."""

    def __init__(self, token: str | None = None) -> None:
        from huggingface_hub import HfApi

        self.api = HfApi(token=token)
        self.token = token

    def snapshot(self, repo_id: str, revision: str | None = None) -> RepoSnapshot:
        from huggingface_hub.utils import GatedRepoError, RepositoryNotFoundError, RevisionNotFoundError

        try:
            info = self.api.model_info(repo_id, revision=revision, files_metadata=True)
        except GatedRepoError as exc:
            raise GatedRepoAccessError(f"{repo_id} is gated: accept its license on the Hub and log in.") from exc
        except (RepositoryNotFoundError, RevisionNotFoundError) as exc:
            raise RepoUnavailableError(f"{repo_id}@{revision or 'main'} is not available: {exc}") from exc

        files = []
        for sib in info.siblings or []:
            lfs = getattr(sib, "lfs", None)
            sha256 = None
            if lfs is not None:
                sha256 = lfs.get("sha256") if isinstance(lfs, dict) else getattr(lfs, "sha256", None)
            files.append(RemoteFile(sib.rfilename, sib.size, sha256, None if sha256 else sib.blob_id))

        card = getattr(info, "card_data", None)
        base = card.get("base_model") if card is not None and hasattr(card, "get") else None
        safetensors = getattr(info, "safetensors", None)
        params = getattr(safetensors, "total", None) if safetensors else None
        gated = getattr(info, "gated", None)
        return RepoSnapshot(
            repo_id=info.id or repo_id,
            sha=info.sha or "",
            files=files,
            license=_license_from(info),
            gated=str(gated) if gated else None,
            pipeline_tag=getattr(info, "pipeline_tag", None),
            library_name=getattr(info, "library_name", None),
            base_model=str(_first(base)) if base else None,
            parameters=params,
            downloads=getattr(info, "downloads", None),
            likes=getattr(info, "likes", None),
            created_at=str(getattr(info, "created_at", "") or "") or None,
            last_modified=str(getattr(info, "last_modified", "") or "") or None,
            tags=list(getattr(info, "tags", None) or []),
        )

    def download(
        self,
        repo_id: str,
        revision: str,
        local_dir: Path,
        files: Sequence[str],
        max_workers: int,
        force: bool = False,
    ) -> None:
        """Download exactly ``files`` at a pinned commit (``force`` re-fetches corrupted files).

        ``snapshot_download`` resumes partial files, skips files that are already
        complete in ``local_dir`` and shows tqdm progress (size + speed).
        """
        from huggingface_hub import snapshot_download

        snapshot_download(
            repo_id=repo_id,
            revision=revision,
            local_dir=str(local_dir),
            allow_patterns=list(files),
            max_workers=max_workers,
            token=self.token,
            force_download=force,
        )

    def list_models(self, author: str, limit: int = 20, sort: str = "downloads") -> list[dict[str, Any]]:
        return [_model_row(m) for m in self.api.list_models(author=author, sort=sort, limit=limit)]  # type: ignore[arg-type]

    def search_models(self, search: str, author: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
        """Full-text search on the Hub (used by the abliterated-model discovery)."""
        found = self.api.list_models(search=search, author=author, sort="downloads", limit=limit)  # type: ignore[arg-type]
        return [_model_row(m) for m in found]


def _model_row(m: Any) -> dict[str, Any]:
    return {
        "repo_id": m.id,
        "downloads": getattr(m, "downloads", None),
        "likes": getattr(m, "likes", None),
        "pipeline_tag": getattr(m, "pipeline_tag", None),
        "created_at": str(getattr(m, "created_at", "") or ""),
        "last_modified": str(getattr(m, "last_modified", "") or ""),
    }


def is_retryable(exc: BaseException) -> bool:
    """Network errors, timeouts, rate limits (429) and 5xx are worth retrying."""
    if isinstance(exc, (RepoUnavailableError, GatedRepoAccessError)):
        return False
    response = getattr(exc, "response", None)
    status = getattr(response, "status_code", None)
    if status is not None:
        return status == 429 or status >= 500
    name = type(exc).__name__.lower()
    return any(k in name for k in ("timeout", "connection", "chunkedencoding", "protocol", "oserror"))


def with_retries(
    func: Callable[[], T],
    retries: int,
    backoff_seconds: float,
    sleep: Callable[[float], None] = time.sleep,
) -> T:
    """Run ``func`` with exponential backoff (backoff, 2x, 4x ... capped at 10 min)."""
    attempt = 0
    while True:
        try:
            return func()
        except Exception as exc:
            attempt += 1
            if attempt > retries or not is_retryable(exc):
                raise
            delay = min(backoff_seconds * 2 ** (attempt - 1), 600)
            get_logger().warning("Attempt %d/%d failed (%s). Retrying in %.0fs", attempt, retries, exc, delay)
            sleep(delay)
