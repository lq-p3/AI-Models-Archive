"""Configuration loading.

The whole system is driven by a single ``config.yaml`` file. Values can be
overridden with environment variables prefixed ``AIA_`` (see ``.env.example``),
which is handy in Colab where the archive root differs from a local machine.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

DEFAULT_CATEGORIES: tuple[str, ...] = (
    "Original-Models",
    "Abliterated-Models",
    "Coding-Models",
    "Reasoning-Models",
    "Arabic-Models",
    "Vision-Models",
    "Multimodal-Models",
    "Audio-Models",
    "Embedding-Models",
    "Reranking-Models",
)

SUPPORT_DIRS: tuple[str, ...] = (
    "Docker-Images",
    "Runtime-Environments",
    "Documentation",
    "Reports",
    "Model-Registry",
    "Logs",
    "Scripts",
)


@dataclass(frozen=True)
class StorageConfig:
    reserve_gb: float = 10.0
    max_download_gb: float = 20.0


@dataclass(frozen=True)
class DownloadConfig:
    max_workers: int = 4
    max_retries: int = 5
    backoff_seconds: float = 10.0
    always_include: tuple[str, ...] = (
        "README.md",
        "LICENSE*",
        "NOTICE*",
        "USE_POLICY*",
        "*.md",
        "config.json",
        "generation_config.json",
        "tokenizer*",
        "special_tokens_map.json",
        "vocab*",
        "merges.txt",
        "preprocessor_config.json",
        "chat_template*",
    )


@dataclass(frozen=True)
class HardwareProfile:
    name: str = "MacBook Pro M2 8GB"
    ram_gb: float = 8.0
    usable_fraction: float = 0.65


@dataclass(frozen=True)
class AbliteratedConfig:
    """Settings of the abliterated-model discovery and full-repository archiving."""

    catalog_path: Path = Path("data/abliterated_catalog.yaml")
    category: str = "Abliterated-Models"
    families: tuple[str, ...] = ("Qwen", "Llama", "DeepSeek", "Gemma", "Mistral", "Phi")
    # Publishers of the abliteration itself (method authors with documented work).
    trusted_authors: tuple[str, ...] = ("huihui-ai", "mlabonne", "failspy")
    # Well-known quantizers that republish trusted weights as GGUF.
    trusted_quantizers: tuple[str, ...] = ("mradermacher", "bartowski")
    # Discovery: results per family search.
    search_limit: int = 40


@dataclass(frozen=True)
class AppConfig:
    archive_root: Path
    categories: tuple[str, ...] = DEFAULT_CATEGORIES
    support_dirs: tuple[str, ...] = SUPPORT_DIRS
    storage: StorageConfig = field(default_factory=StorageConfig)
    download: DownloadConfig = field(default_factory=DownloadConfig)
    hardware: HardwareProfile = field(default_factory=HardwareProfile)
    tracked_authors: tuple[str, ...] = ()
    catalog_path: Path = Path("data/model_catalog.yaml")
    abliterated: AbliteratedConfig = field(default_factory=AbliteratedConfig)

    @property
    def registry_path(self) -> Path:
        return self.archive_root / "Model-Registry" / "registry.db"

    @property
    def logs_dir(self) -> Path:
        return self.archive_root / "Logs"

    @property
    def reports_dir(self) -> Path:
        return self.archive_root / "Reports"


def _tuple(value: Any, default: tuple[str, ...]) -> tuple[str, ...]:
    if value is None:
        return default
    return tuple(str(v) for v in value)


def load_config(path: str | Path = "config.yaml") -> AppConfig:
    """Load ``config.yaml`` and apply ``AIA_*`` environment overrides."""
    path = Path(path)
    raw: dict[str, Any] = {}
    if path.exists():
        raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}

    root = os.environ.get("AIA_ARCHIVE_ROOT") or raw.get("archive_root") or "./AI-Archive"
    storage_raw = raw.get("storage", {}) or {}
    download_raw = raw.get("download", {}) or {}
    hw_raw = raw.get("hardware", {}) or {}

    storage = StorageConfig(
        reserve_gb=float(os.environ.get("AIA_RESERVE_GB", storage_raw.get("reserve_gb", 10.0))),
        max_download_gb=float(os.environ.get("AIA_MAX_DOWNLOAD_GB", storage_raw.get("max_download_gb", 20.0))),
    )
    defaults = DownloadConfig()
    download = DownloadConfig(
        max_workers=int(download_raw.get("max_workers", defaults.max_workers)),
        max_retries=int(download_raw.get("max_retries", defaults.max_retries)),
        backoff_seconds=float(download_raw.get("backoff_seconds", defaults.backoff_seconds)),
        always_include=_tuple(download_raw.get("always_include"), defaults.always_include),
    )
    hardware = HardwareProfile(
        name=str(hw_raw.get("name", HardwareProfile.name)),
        ram_gb=float(hw_raw.get("ram_gb", HardwareProfile.ram_gb)),
        usable_fraction=float(hw_raw.get("usable_fraction", HardwareProfile.usable_fraction)),
    )
    catalog = Path(raw.get("catalog_path", "data/model_catalog.yaml"))
    if not catalog.is_absolute():
        catalog = (path.parent / catalog).resolve()

    ab_raw = raw.get("abliterated", {}) or {}
    ab_defaults = AbliteratedConfig()
    ab_catalog = Path(ab_raw.get("catalog_path", ab_defaults.catalog_path))
    if not ab_catalog.is_absolute():
        ab_catalog = (path.parent / ab_catalog).resolve()
    abliterated = AbliteratedConfig(
        catalog_path=ab_catalog,
        category=str(ab_raw.get("category", ab_defaults.category)),
        families=_tuple(ab_raw.get("families"), ab_defaults.families),
        trusted_authors=_tuple(ab_raw.get("trusted_authors"), ab_defaults.trusted_authors),
        trusted_quantizers=_tuple(ab_raw.get("trusted_quantizers"), ab_defaults.trusted_quantizers),
        search_limit=int(ab_raw.get("search_limit", ab_defaults.search_limit)),
    )

    return AppConfig(
        archive_root=Path(root).expanduser(),
        categories=_tuple(raw.get("categories"), DEFAULT_CATEGORIES),
        support_dirs=_tuple(raw.get("support_dirs"), SUPPORT_DIRS),
        storage=storage,
        download=download,
        hardware=hardware,
        tracked_authors=_tuple(raw.get("tracked_authors"), ()),
        catalog_path=catalog,
        abliterated=abliterated,
    )
