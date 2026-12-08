"""Storage management: folder layout, free-space checks and download budgets.

Nothing in this module deletes files. Folders are only ever created.
"""

from __future__ import annotations

import re
import shutil
from dataclasses import dataclass, field
from pathlib import Path

from .config import AppConfig

GB = 1024**3


def human_size(num_bytes: float) -> str:
    """Format bytes using binary units (1 GB = 1024**3 bytes)."""
    value = float(num_bytes)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if abs(value) < 1024 or unit == "TB":
            return f"{value:.0f} {unit}" if unit == "B" else f"{value:.2f} {unit}"
        value /= 1024
    return f"{value:.2f} TB"


def slugify(value: str) -> str:
    """Make a safe folder name from a repo id such as ``Qwen/Qwen3-4B-GGUF``."""
    value = value.replace("/", "__")
    return re.sub(r"[^A-Za-z0-9._\-]+", "-", value).strip("-")


@dataclass(frozen=True)
class DiskStatus:
    total_bytes: int
    used_bytes: int
    free_bytes: int
    source: str

    @property
    def reliable(self) -> bool:
        return self.total_bytes > 0


def disk_status(path: Path) -> DiskStatus:
    """Read free space for the filesystem holding ``path``.

    On Colab, ``/content/drive`` is a FUSE mount whose numbers come from your
    Google Drive quota. They are usually right but may lag behind; the dashboard
    labels them as "reported by the filesystem".
    """
    probe = path
    while not probe.exists() and probe != probe.parent:
        probe = probe.parent
    try:
        usage = shutil.disk_usage(probe)
    except OSError:
        return DiskStatus(0, 0, 0, source="unavailable")
    return DiskStatus(usage.total, usage.used, usage.free, source=f"shutil.disk_usage({probe})")


def folder_size(path: Path) -> int:
    """Total size of regular files under ``path`` (symlinks are not followed)."""
    if not path.exists():
        return 0
    return sum(p.stat().st_size for p in path.rglob("*") if p.is_file() and not p.is_symlink())


@dataclass
class StoragePlan:
    required_bytes: int
    free_bytes: int
    reserve_bytes: int
    limit_bytes: int
    reasons: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.reasons

    @property
    def free_after_bytes(self) -> int:
        return self.free_bytes - self.required_bytes

    def summary(self) -> str:
        lines = [
            f"Required download : {human_size(self.required_bytes)}",
            f"Free space now    : {human_size(self.free_bytes)}",
            f"Free after        : {human_size(self.free_after_bytes)}",
            f"Safety reserve    : {human_size(self.reserve_bytes)}",
            f"Per-run limit     : {human_size(self.limit_bytes)}",
            f"Decision          : {'OK' if self.ok else 'BLOCKED'}",
        ]
        lines += [f"  - {r}" for r in self.reasons]
        return "\n".join(lines)


def plan_storage(
    required_bytes: int,
    free_bytes: int,
    reserve_gb: float,
    max_download_gb: float,
) -> StoragePlan:
    """Decide whether a download of ``required_bytes`` is allowed."""
    plan = StoragePlan(
        required_bytes=required_bytes,
        free_bytes=free_bytes,
        reserve_bytes=int(reserve_gb * GB),
        limit_bytes=int(max_download_gb * GB),
    )
    if required_bytes > plan.limit_bytes:
        plan.reasons.append(
            f"Download ({human_size(required_bytes)}) exceeds your per-run limit "
            f"({human_size(plan.limit_bytes)}). Raise storage.max_download_gb or select fewer files."
        )
    if plan.free_after_bytes < plan.reserve_bytes:
        plan.reasons.append(
            f"Not enough free space: {human_size(free_bytes)} free, need "
            f"{human_size(required_bytes)} + {human_size(plan.reserve_bytes)} reserve."
        )
    return plan


class StorageManager:
    """Owns the on-disk layout of the archive."""

    def __init__(self, config: AppConfig) -> None:
        self.config = config
        self.root = config.archive_root

    def ensure_structure(self) -> list[Path]:
        """Create missing top-level folders. Returns the folders that were created."""
        created: list[Path] = []
        for name in (*self.config.categories, *self.config.support_dirs):
            folder = self.root / name
            if not folder.exists():
                folder.mkdir(parents=True, exist_ok=True)
                created.append(folder)
        return created

    def model_dir(
        self, category: str, family: str, repo_id: str, revision: str, developer_layout: bool = False
    ) -> Path:
        """``<root>/<Category>/<Family>/<owner__repo>/<revision[:12]>`` (default layout).

        With ``developer_layout`` (used for Abliterated-Models):
        ``<root>/<Category>/<Family>/<Developer>/<repo-name>/<revision[:12]>``.
        Each revision gets its own folder, so updates never overwrite an older copy.
        """
        if category not in self.config.categories:
            raise ValueError(f"Unknown category {category!r}. Valid: {', '.join(self.config.categories)}")
        base = self.root / category / slugify(family)
        if developer_layout and "/" in repo_id:
            owner, name = repo_id.split("/", 1)
            return base / slugify(owner) / slugify(name) / revision[:12]
        return base / slugify(repo_id) / revision[:12]

    def status(self) -> DiskStatus:
        return disk_status(self.root)

    def plan(self, required_bytes: int) -> StoragePlan:
        return plan_storage(
            required_bytes,
            self.status().free_bytes,
            self.config.storage.reserve_gb,
            self.config.storage.max_download_gb,
        )
