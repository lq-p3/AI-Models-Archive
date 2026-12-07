"""Model discovery and pre-download evaluation.

* ``load_catalog``      – read the curated catalog (data/model_catalog.yaml)
* ``refresh``           – re-read live metadata + exact sizes from the Hub
* ``discover_new``      – list recent/popular repos from tracked authors
* ``evaluation_table``  – the decision table requested before any download
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pandas as pd
import yaml

from .archive_manager import select_files
from .config import AppConfig
from .hub_client import GatedRepoAccessError, HubBackend, RepoUnavailableError
from .logging_setup import log_event
from .storage_manager import GB

PRIORITIES = ("Critical", "High", "Medium", "Low")


@dataclass
class CatalogEntry:
    repo_id: str
    family: str
    category: str
    priority: str
    developer: str = ""
    model_type: str = ""
    params: str = ""
    license: str = ""
    gated: Any = False
    revision_checked: str = ""
    created: str = ""
    last_modified: str = ""
    downloads: int | None = None
    likes: int | None = None
    formats: list[str] = field(default_factory=list)
    allow_patterns: list[str] = field(default_factory=list)
    est_selected_gb: float | None = None
    mac_m2_8gb: str = ""
    reason: str = ""
    risks: str = ""
    status: str = "candidate"

    @property
    def url(self) -> str:
        return f"https://huggingface.co/{self.repo_id}"


def load_catalog(path: Path) -> list[CatalogEntry]:
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    entries = []
    known = set(CatalogEntry.__dataclass_fields__)
    for item in raw.get("models", []):
        unknown = set(item) - known
        if unknown:
            raise ValueError(f"{item.get('repo_id')}: unknown catalog fields {sorted(unknown)}")
        if item.get("priority") not in PRIORITIES:
            raise ValueError(f"{item.get('repo_id')}: priority must be one of {PRIORITIES}")
        entries.append(CatalogEntry(**item))
    return entries


def mac_fit(size_bytes: int, ram_gb: float, usable_fraction: float) -> str:
    """Rough fit of a single model file into unified memory.

    Weights are memory-mapped; we add ~20 % for KV cache and runtime overhead.
    """
    need = size_bytes * 1.2 / GB
    budget = ram_gb * usable_fraction
    if need <= budget * 0.6:
        return "Good"
    if need <= budget:
        return "Tight"
    return "No"


def largest_weight_bytes(sizes: dict[str, int]) -> int:
    weights = [s for p, s in sizes.items() if p.endswith((".gguf", ".safetensors", ".bin", ".pth", ".pt"))]
    return max(weights, default=0)


def refresh(entries: list[CatalogEntry], backend: HubBackend, config: AppConfig) -> pd.DataFrame:
    """Fetch live metadata for every catalog entry and compute exact selection sizes."""
    rows = []
    for entry in entries:
        row: dict[str, Any] = {"repo_id": entry.repo_id, "priority": entry.priority, "category": entry.category}
        try:
            snap = backend.snapshot(entry.repo_id)
        except RepoUnavailableError as exc:
            row.update(availability="UNAVAILABLE", error=str(exc))
            log_event(logging.WARNING, "repo unavailable", repo_id=entry.repo_id)
        except GatedRepoAccessError as exc:
            row.update(availability="GATED", error=str(exc))
        else:
            selected = select_files(snap.files, entry.allow_patterns, [], config.download.always_include)
            sizes = {f.path: f.size or 0 for f in selected}
            row.update(
                availability="OK",
                live_repo_id=snap.repo_id,
                renamed=snap.repo_id != entry.repo_id,
                revision=snap.sha,
                changed_since_catalog=bool(entry.revision_checked) and snap.sha != entry.revision_checked,
                license_live=snap.license,
                license_changed=bool(entry.license) and snap.license not in (None, entry.license.split()[0]),
                downloads=snap.downloads,
                likes=snap.likes,
                repo_total_gb=round(snap.total_bytes / GB, 2),
                selected_gb=round(sum(sizes.values()) / GB, 2),
                mac_fit=mac_fit(largest_weight_bytes(sizes), config.hardware.ram_gb, config.hardware.usable_fraction),
                code_files=", ".join(snap.code_files),
            )
        rows.append(row)
    return pd.DataFrame(rows)


def discover_new(backend: HubBackend, authors: list[str], known: set[str], limit: int = 15) -> pd.DataFrame:
    """Popular and recently updated repos from tracked authors that are not yet in the catalog."""
    rows = []
    for author in authors:
        for sort in ("downloads", "last_modified"):
            try:
                models = backend.list_models(author=author, limit=limit, sort=sort)
            except Exception as exc:  # noqa: BLE001 - one failing author must not stop the scan
                log_event(logging.WARNING, "list_models failed", author=author, error=str(exc))
                continue
            for m in models:
                if m["repo_id"] not in known:
                    rows.append({**m, "author": author, "found_by": sort})
    df = pd.DataFrame(rows)
    return df.drop_duplicates("repo_id") if not df.empty else df


EVALUATION_COLUMNS = {
    "repo_id": "Model",
    "developer": "Developer",
    "url": "Hugging Face URL",
    "created": "Published",
    "last_modified": "Last update",
    "params": "Parameters",
    "downloads": "Downloads",
    "likes": "Likes",
    "license": "License",
    "gated": "Gated",
    "model_type": "Type",
    "category": "Category",
    "formats": "Formats",
    "est_selected_gb": "Selected size (GB, approx.)",
    "mac_m2_8gb": "Mac M2 8GB",
    "priority": "Priority",
    "reason": "Why archive",
    "risks": "Risks / limits",
    "allow_patterns": "Files to archive",
}


def evaluation_table(entries: list[CatalogEntry]) -> pd.DataFrame:
    order = {p: i for i, p in enumerate(PRIORITIES)}
    rows = []
    for e in sorted(entries, key=lambda e: (order[e.priority], e.category, e.repo_id)):
        row = {k: getattr(e, k) for k in EVALUATION_COLUMNS}
        row["formats"] = ", ".join(e.formats)
        row["allow_patterns"] = ", ".join(e.allow_patterns) or "whole repo"
        row["gated"] = str(e.gated) if e.gated else "no"
        rows.append(row)
    return pd.DataFrame(rows).rename(columns=EVALUATION_COLUMNS)


def write_evaluation_report(entries: list[CatalogEntry], out_dir: Path) -> dict[str, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    df = evaluation_table(entries)
    paths = {"csv": out_dir / "model_evaluation.csv", "xlsx": out_dir / "model_evaluation.xlsx"}
    df.to_csv(paths["csv"], index=False)
    df.to_excel(paths["xlsx"], index=False, sheet_name="evaluation")
    return paths
