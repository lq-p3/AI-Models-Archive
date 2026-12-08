"""Abliterated models: discovery, verification and full-repository archiving.

An *abliterated* model is a copy of an open-weight model whose refusal direction
was removed from the weights (Arditi et al., 2024, "Refusal in Language Models Is
Mediated by a Single Direction"). The weights and their quantizations are often
published in separate repositories by different people, so this module treats
every repository on its own and links them to one *model group* (the original).

Pipeline
--------
1. ``discover``          search the Hub per family, classify, score the publisher
2. ``verify_repo``       re-read live metadata (commit, license, gated, sizes)
3. ``AbliteratedArchiver.plan``     exact download list + one storage decision
4. ``AbliteratedArchiver.archive``  only with an explicit approval of the bytes
5. ``progress`` / ``versions`` / ``write_report``  dashboard and reports

Archive layout (see ``StorageManager.model_dir``)::

    <root>/Abliterated-Models/<Family>/<Developer>/<repo-name>/<commit[:12]>/

Safety rules are those of ``ArchiveManager``: pinned commits, nothing deleted,
existing healthy files are never downloaded again, repository code is stored
as files and never executed, gated repos are never bypassed.
"""

from __future__ import annotations

import json
import logging
import math
import re
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pandas as pd
import yaml

from .archive_manager import ArchiveManager, ArchivePlan, ArchiveRequest
from .config import AppConfig
from .hub_client import GatedRepoAccessError, HubBackend, RepoUnavailableError, with_retries
from .logging_setup import log_event
from .model_registry import ModelRegistry, now_iso
from .storage_manager import GB, StoragePlan, folder_size, human_size, plan_storage

ROLES = ("weights", "gguf")

# Order matters: "DeepSeek-R1-Distill-Qwen" is a DeepSeek model, not a Qwen one.
FAMILY_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("DeepSeek", re.compile(r"deepseek", re.I)),
    ("Qwen", re.compile(r"qwen|qwq", re.I)),
    ("Llama", re.compile(r"llama", re.I)),
    ("Gemma", re.compile(r"gemma", re.I)),
    ("Mistral", re.compile(r"mistral|ministral|mixtral|codestral|devstral|magistral", re.I)),
    # "phi-3", "Phi4", "phi_4" but not "dolphin" or "Philadelphia"
    ("Phi", re.compile(r"(?<![a-z])phi(?=[-_.\d ]|$)", re.I)),
)
ABLITERATED = re.compile(r"abliterat", re.I)
QUANT = re.compile(
    r"(?P<mm>mmproj[-_.])?(?P<q>i?q\d(?:_k)?(?:_[a-z0-9]+)?|bf16|f16|fp16|f32|fp32|mxfp4)(?=[-_.]|$)",
    re.I,
)


# --------------------------------------------------------------------- classify
def is_abliterated(repo_id: str) -> bool:
    return bool(ABLITERATED.search(repo_id))


def classify_family(repo_id: str) -> str | None:
    """Model family from the repository name (``None`` if not one of the six families)."""
    name = repo_id.split("/", 1)[-1]
    for family, pattern in FAMILY_PATTERNS:
        if pattern.search(name):
            return family
    return None


def trust_tier(repo_id: str, trusted_authors: Sequence[str], trusted_quantizers: Sequence[str]) -> str:
    """How much the publisher has been vetted. A label, not a guarantee of quality."""
    owner = repo_id.split("/", 1)[0].lower()
    if owner in {a.lower() for a in trusted_authors}:
        return "trusted-abliterator"
    if owner in {q.lower() for q in trusted_quantizers}:
        return "trusted-quantizer"
    return "community-unverified"


def quant_level(path: str) -> str | None:
    """``Q4_K_M``, ``IQ4_XS``, ``BF16``, ``MMPROJ-F16`` … from a GGUF file name."""
    if not path.lower().endswith(".gguf"):
        return None
    stem = path.rsplit("/", 1)[-1][: -len(".gguf")]
    matches = list(QUANT.finditer(stem))
    if not matches:
        return "UNKNOWN"
    m = matches[-1]
    level = m.group("q").upper()
    return f"MMPROJ-{level}" if m.group("mm") else level


def file_kind(path: str) -> str:
    name = path.rsplit("/", 1)[-1].lower()
    if name.endswith(".gguf"):
        return "gguf"
    if name.endswith((".safetensors", ".bin", ".pt", ".pth")) or name == "model.safetensors.index.json":
        return "weights"
    if name.startswith(("license", "notice", "use_policy")):
        return "license"
    if name.endswith(".py"):
        return "code"
    if name.startswith(("tokenizer", "vocab", "merges", "special_tokens", "added_tokens", "tekken")):
        return "tokenizer"
    if name.endswith((".md", ".txt")):
        return "docs"
    if name.endswith((".json", ".jinja", ".yaml")):
        return "config"
    return "other"


# ---------------------------------------------------------------------- catalog
@dataclass
class OriginalModel:
    repo_id: str
    developer: str
    license: str | None = None
    gated: Any = False
    revision_checked: str = ""
    total_bytes: int | None = None
    used_storage_bytes: int | None = None


@dataclass
class Variant:
    repo_id: str
    role: str
    developer: str
    files: dict[str, int]
    license: str | None = None
    gated: Any = False
    base_model: str | None = None
    revision_checked: str = ""
    last_modified: str = ""
    license_link: str | None = None
    notes: str = ""

    @property
    def total_bytes(self) -> int:
        return sum(self.files.values())

    @property
    def quant_levels(self) -> list[str]:
        return sorted({q for p in self.files if (q := quant_level(p))})

    @property
    def code_files(self) -> list[str]:
        return [p for p in self.files if p.endswith(".py")]

    @property
    def has_license_file(self) -> bool:
        return any(file_kind(p) == "license" for p in self.files)

    @property
    def formats(self) -> list[str]:
        kinds = {file_kind(p) for p in self.files}
        out = []
        if "weights" in kinds:
            out.append("safetensors")
        if "gguf" in kinds:
            out.append("gguf")
        return out


@dataclass
class ModelGroup:
    id: str
    family: str
    original: OriginalModel
    variants: list[Variant]
    params: str = ""

    def variant(self, role: str) -> Variant | None:
        return next((v for v in self.variants if v.role == role), None)


def load_abliterated_catalog(path: Path, families: Sequence[str] | None = None) -> list[ModelGroup]:
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    groups: list[ModelGroup] = []
    seen: set[str] = set()
    for item in raw.get("groups", []):
        family = item["family"]
        if families and family not in families:
            raise ValueError(f"{item['id']}: family {family!r} is not one of {list(families)}")
        variants = []
        for v in item.get("variants", []):
            if v["role"] not in ROLES:
                raise ValueError(f"{v['repo_id']}: role must be one of {ROLES}")
            if v["repo_id"] in seen:
                raise ValueError(f"{v['repo_id']} appears twice in the catalog")
            if not re.fullmatch(r"[\w.\-]+/[\w.\-]+", v["repo_id"]):
                raise ValueError(f"{v['repo_id']}: not a valid owner/name repo id")
            seen.add(v["repo_id"])
            variants.append(Variant(**v))
        groups.append(
            ModelGroup(
                id=item["id"],
                family=family,
                params=str(item.get("params", "")),
                original=OriginalModel(**item["original"]),
                variants=variants,
            )
        )
    return groups


def select(
    groups: Sequence[ModelGroup],
    group_ids: Iterable[str] = (),
    roles: Iterable[str] = ROLES,
    families: Iterable[str] = (),
) -> list[tuple[ModelGroup, Variant]]:
    """Pick (group, variant) pairs. Empty filters mean "all"."""
    ids, fams, wanted = set(group_ids), set(families), set(roles) or set(ROLES)
    unknown = ids - {g.id for g in groups}
    if unknown:
        raise KeyError(f"Unknown group id(s): {sorted(unknown)}")
    return [
        (g, v)
        for g in groups
        if (not ids or g.id in ids) and (not fams or g.family in fams)
        for v in g.variants
        if v.role in wanted
    ]


def _gb(num: int | None) -> float | None:
    return None if num is None else round(num / GB, 2)


def catalog_dataframe(groups: Sequence[ModelGroup], cfg: AppConfig) -> pd.DataFrame:
    ab = cfg.abliterated
    rows = []
    for g in groups:
        for v in g.variants:
            rows.append(
                {
                    "group": g.id,
                    "family": g.family,
                    "params": g.params,
                    "repo_id": v.repo_id,
                    "role": v.role,
                    "developer": v.developer,
                    "trust": trust_tier(v.repo_id, ab.trusted_authors, ab.trusted_quantizers),
                    "license": v.license or "undeclared",
                    "license_file": v.has_license_file,
                    "gated": bool(v.gated),
                    "size_gb": _gb(v.total_bytes),
                    "files": len(v.files),
                    "formats": ", ".join(v.formats),
                    "quant_levels": ", ".join(v.quant_levels),
                    "code_files": ", ".join(v.code_files),
                    "revision_checked": v.revision_checked,
                    "last_modified": v.last_modified,
                    "original": g.original.repo_id,
                    "url": f"https://huggingface.co/{v.repo_id}",
                }
            )
    return pd.DataFrame(rows)


def comparison_dataframe(groups: Sequence[ModelGroup]) -> pd.DataFrame:
    """Original model vs. its abliterated weights and GGUF quantizations."""
    rows = []
    for g in groups:
        w, q = g.variant("weights"), g.variant("gguf")
        o = g.original
        rows.append(
            {
                "family": g.family,
                "params": g.params,
                "original": o.repo_id,
                "original_license": o.license,
                "original_gated": o.gated or False,
                "original_size_gb": _gb(o.total_bytes),
                "abliterated_weights": w.repo_id if w else None,
                "weights_license": (w.license or "undeclared") if w else None,
                "weights_size_gb": _gb(w.total_bytes) if w else None,
                "gguf_repo": q.repo_id if q else None,
                "gguf_size_gb": _gb(q.total_bytes) if q else None,
                "gguf_levels": len([lv for lv in q.quant_levels if not lv.startswith("MMPROJ")]) if q else 0,
                "license_matches_original": bool(w and w.license and o.license and w.license == o.license),
                "gating_dropped": bool(o.gated) and bool(w) and not (w.gated if w else False),
            }
        )
    return pd.DataFrame(rows)


# -------------------------------------------------------------------- discovery
def discover(
    backend: HubBackend,
    cfg: AppConfig,
    families: Sequence[str] | None = None,
    known: set[str] | None = None,
    query: str = "",
) -> pd.DataFrame:
    """Search the Hub for abliterated repos of each family.

    Results are *candidates*: they must pass ``verify_repo`` (and a human
    review of the model card) before they are added to the catalog.
    """
    ab = cfg.abliterated
    known = known or set()
    rows: dict[str, dict[str, Any]] = {}
    for family in families or ab.families:
        search = f"{family} {query} abliterated".replace("  ", " ")
        try:
            found = backend.search_models(search, None, ab.search_limit)
        except Exception as exc:  # noqa: BLE001 - one failed search must not stop the others
            log_event(logging.WARNING, "abliterated search failed", family=family, error=str(exc))
            continue
        for m in found:
            repo = m["repo_id"]
            if not is_abliterated(repo) or classify_family(repo) != family or repo in rows:
                continue
            rows[repo] = {
                "repo_id": repo,
                "family": family,
                "author": repo.split("/", 1)[0],
                "trust": trust_tier(repo, ab.trusted_authors, ab.trusted_quantizers),
                "kind_guess": "gguf" if "gguf" in repo.lower() else "weights",
                "downloads": m.get("downloads"),
                "likes": m.get("likes"),
                "last_modified": m.get("last_modified"),
                "in_catalog": repo in known,
                "url": f"https://huggingface.co/{repo}",
            }
    order = {"trusted-abliterator": 0, "trusted-quantizer": 1, "community-unverified": 2}
    df = pd.DataFrame(list(rows.values()))
    if df.empty:
        return df
    df["_t"] = df["trust"].map(order)
    df = df.sort_values(["family", "_t", "downloads"], ascending=[True, True, False]).drop(columns="_t")
    return df.reset_index(drop=True)


def verify_repo(
    backend: HubBackend, repo_id: str, expected: Variant | None = None, retries: int = 3, backoff: float = 5.0
) -> dict[str, Any]:
    """Live check of one repository against its catalog entry."""
    row: dict[str, Any] = {"repo_id": repo_id}
    try:
        snap = with_retries(lambda: backend.snapshot(repo_id), retries, backoff)
    except RepoUnavailableError as exc:
        return {**row, "availability": "UNAVAILABLE", "error": str(exc)}
    except GatedRepoAccessError as exc:
        return {**row, "availability": "GATED", "error": str(exc)}
    sizes = {f.path: f.size or 0 for f in snap.files}
    row.update(
        availability="OK",
        live_repo_id=snap.repo_id,
        renamed=snap.repo_id != repo_id,
        revision=snap.sha,
        license=snap.license or "undeclared",
        gated=snap.gated or False,
        base_model=snap.base_model,
        size_gb=_gb(snap.total_bytes),
        files=len(snap.files),
        quant_levels=", ".join(sorted({q for p in sizes if (q := quant_level(p))})),
        code_files=", ".join(snap.code_files),
        license_file=any(file_kind(p) == "license" for p in sizes),
    )
    if expected is not None:
        row.update(
            changed_since_catalog=bool(expected.revision_checked) and snap.sha != expected.revision_checked,
            size_changed=snap.total_bytes != expected.total_bytes,
            license_changed=(snap.license or None) != (expected.license or None),
        )
    return row


# -------------------------------------------------------------------- archiving
class ApprovalRequired(RuntimeError):
    """Raised when a batch is started without approving its exact download size."""


@dataclass
class BatchItem:
    group: ModelGroup
    variant: Variant
    request: ArchiveRequest
    plan: ArchivePlan | None = None
    error: str | None = None

    @property
    def download_bytes(self) -> int:
        return self.plan.download_bytes if self.plan else 0


@dataclass
class BatchPlan:
    items: list[BatchItem]
    storage: StoragePlan
    run_limit_bytes: int

    @property
    def download_bytes(self) -> int:
        return sum(i.download_bytes for i in self.items)

    @property
    def selected_bytes(self) -> int:
        return sum(i.plan.selected_bytes for i in self.items if i.plan)

    @property
    def exceeds_run_limit(self) -> bool:
        return self.download_bytes > self.run_limit_bytes

    @property
    def approval_gb(self) -> float:
        """The figure the user must type to approve (rounded up to 0.01 GB)."""
        return math.ceil(self.download_bytes / GB * 100) / 100

    def table(self) -> pd.DataFrame:
        rows = []
        for i in self.items:
            p = i.plan
            rows.append(
                {
                    "family": i.group.family,
                    "repo_id": i.variant.repo_id,
                    "role": i.variant.role,
                    "revision": p.snapshot.sha[:12] if p else None,
                    "files": len(p.selected) if p else None,
                    "repo_size": human_size(p.selected_bytes) if p else None,
                    "already_present": len(p.already_present) if p else None,
                    "to_download": human_size(p.download_bytes) if p else None,
                    "target": str(p.target_dir) if p else None,
                    "warnings": " | ".join(p.warnings) if p else None,
                    "error": i.error,
                }
            )
        return pd.DataFrame(rows)

    def describe(self) -> str:
        lines = [
            f"Repositories   : {len(self.items)} ({sum(1 for i in self.items if i.error)} with errors)",
            f"Full repo size : {human_size(self.selected_bytes)}",
            f"To download    : {human_size(self.download_bytes)}",
            "",
            self.storage.summary(),
        ]
        if self.exceeds_run_limit:
            lines.append(
                f"NOTE: above the per-run limit ({human_size(self.run_limit_bytes)}). "
                "Your explicit approval of the exact size replaces that limit; free space and reserve still apply."
            )
        lines.append(f"Approve with   : --approve-gb {self.approval_gb}")
        return "\n".join(lines)


@dataclass
class ItemResult:
    repo_id: str
    status: str
    target: str | None = None
    integrity: dict[str, int] = field(default_factory=dict)
    error: str | None = None


ProgressFn = Callable[[int, int, str], None]


class AbliteratedArchiver:
    def __init__(self, config: AppConfig, backend: HubBackend, registry: ModelRegistry) -> None:
        self.config = config
        self.backend = backend
        self.registry = registry
        self.manager = ArchiveManager(config, backend, registry)

    def request(self, group: ModelGroup, variant: Variant, latest: bool = False) -> ArchiveRequest:
        """Whole repository (no allow patterns), developer layout, pinned commit.

        By default the commit verified in the catalog is used, so the sizes you
        approve are the sizes you get. ``latest=True`` archives the current
        ``main`` into a new revision folder instead.
        """
        return ArchiveRequest(
            repo_id=variant.repo_id,
            category=self.config.abliterated.category,
            family=group.family,
            revision=None if latest else (variant.revision_checked or None),
            allow_patterns=[],
            notes=f"abliterated · group={group.id} · role={variant.role} · original={group.original.repo_id}",
            developer_layout=True,
        )

    def plan(self, selection: Sequence[tuple[ModelGroup, Variant]], latest: bool = False) -> BatchPlan:
        items = []
        for group, variant in selection:
            item = BatchItem(group, variant, self.request(group, variant, latest))
            try:
                item.plan = self.manager.plan(item.request)
            except (RepoUnavailableError, GatedRepoAccessError) as exc:
                item.error = str(exc)
            except Exception as exc:  # noqa: BLE001 - keep planning the other repos
                item.error = f"{type(exc).__name__}: {exc}"
            items.append(item)
        total = sum(i.download_bytes for i in items)
        free = self.manager.storage.status().free_bytes
        # One storage decision for the whole batch. The per-run limit is replaced
        # by the explicit approval, so it is reported but not blocking here.
        storage = plan_storage(total, free, self.config.storage.reserve_gb, self.config.storage.max_download_gb)
        storage.reasons = [r for r in storage.reasons if "per-run limit" not in r]
        batch = BatchPlan(items, storage, int(self.config.storage.max_download_gb * GB))
        log_event(logging.INFO, "abliterated plan", repos=len(items), download_bytes=total, storage_ok=storage.ok)
        return batch

    def archive(
        self, batch: BatchPlan, approved_gb: float | None, progress: ProgressFn | None = None
    ) -> list[ItemResult]:
        """Download every planned repo. Requires ``approved_gb >= batch.approval_gb``."""
        if batch.download_bytes and (approved_gb is None or approved_gb + 1e-9 < batch.approval_gb):
            raise ApprovalRequired(
                f"This batch downloads {human_size(batch.download_bytes)}. "
                f"Review the plan, then approve it with approved_gb={batch.approval_gb}."
            )
        if not batch.storage.ok:
            raise RuntimeError("Storage check failed:\n" + "\n".join(batch.storage.reasons))

        results: list[ItemResult] = []
        todo = [i for i in batch.items if i.plan and not i.error]
        for n, item in enumerate(batch.items, start=1):
            repo = item.variant.repo_id
            if item.error or item.plan is None:
                results.append(ItemResult(repo, "skipped", error=item.error))
                continue
            if progress:
                progress(n, len(batch.items), repo)
            try:
                # force=True only lifts the per-run size limit (approved above);
                # free space and reserve are still checked for every repo.
                result = self.manager.archive(item.request, force=True)
            except Exception as exc:  # noqa: BLE001 - continue with the next repo; re-run resumes
                results.append(ItemResult(repo, "failed", str(item.plan.target_dir), error=str(exc)))
                continue
            write_notice(result.plan.target_dir, item.group, item.variant, result.plan.snapshot.sha)
            self.registry.link_variant(
                repo, item.group.original.repo_id, item.group.id, item.variant.role, item.group.family
            )
            counts: dict[str, int] = {}
            for c in result.checks:
                counts[c.status.value] = counts.get(c.status.value, 0) + 1
            results.append(ItemResult(repo, result.status, str(result.plan.target_dir), counts))
        log_event(
            logging.INFO, "abliterated batch done", repos=len(todo), results={r.repo_id: r.status for r in results}
        )
        if progress:
            progress(len(batch.items), len(batch.items), "done")
        return results


# --------------------------------------------------------------- notice/progress
def write_notice(target: Path, group: ModelGroup, variant: Variant, revision: str) -> Path:
    """``ABLITERATION_NOTICE.md`` next to the weights: provenance, license duties, risks."""
    o = group.original
    license_line = variant.license or "not declared in the repository metadata"
    link = f" ({variant.license_link})" if variant.license_link else ""
    code = ", ".join(f"`{p}`" for p in variant.code_files) or "none"
    text = f"""# Abliterated model notice — {variant.repo_id}

| Field | Value |
|---|---|
| Repository | https://huggingface.co/{variant.repo_id} |
| Archived commit | `{revision}` |
| Role in group | {variant.role} |
| Publisher | {variant.developer} |
| Declared base model | {variant.base_model or "not declared"} |
| Original model | https://huggingface.co/{o.repo_id} ({o.developer}) |
| Declared license | {license_line}{link} |
| Original license | {o.license or "see original card"}{" — gated on the Hub" if o.gated else ""} |
| Repository code (never executed) | {code} |
| Notice written (UTC) | {now_iso()} |

## What this is

The refusal behaviour of the original model was removed from the weights
("abliteration"). The publisher above made that change, not the original developer.

## License and attribution

* The original model's license and terms (and its acceptable-use policy, if any)
  still apply to this derivative, even when the derivative repository is not gated.
* Keep this folder's `README.md`, `LICENSE*` files and this notice with the weights.
{variant.notes and f"* Catalog note: {variant.notes}" or ""}

## Risks and reliability limits

* Safety guardrails are removed: the model can produce harmful, illegal or
  dangerous content when asked. Use it for research and evaluation only.
* Abliteration can reduce quality (reasoning, factual accuracy, instruction following).
* Quantized files (GGUF) add a second, independent source of quality loss.
* Third-party uploads are not audited by the original developer; integrity checks
  prove the files match the Hub, not that the model is safe or correct.
* Responsibility for any use of these weights lies with the user.
"""
    path = target / "ABLITERATION_NOTICE.md"
    path.write_text(text, encoding="utf-8")
    return path


def partial_bytes(target: Path) -> int:
    """Bytes of interrupted transfers kept by ``huggingface_hub`` for resume."""
    cache = target / ".cache" / "huggingface"
    if not cache.exists():
        return 0
    return sum(p.stat().st_size for p in cache.rglob("*.incomplete") if p.is_file())


def progress(batch: BatchPlan) -> pd.DataFrame:
    """Download progress read from disk (works during and after an interruption)."""
    rows = []
    for i in batch.items:
        if not i.plan:
            rows.append({"repo_id": i.variant.repo_id, "expected": 0, "on_disk": 0, "percent": 0.0, "state": "error"})
            continue
        expected = i.plan.selected_bytes
        done = 0
        for f in i.plan.selected:
            path = i.plan.target_dir / f.path
            if path.is_file() and (f.size is None or path.stat().st_size == f.size):
                done += f.size or path.stat().st_size
        partial = partial_bytes(i.plan.target_dir)
        on_disk = min(done + partial, expected) if expected else 0
        pct = round(100 * on_disk / expected, 1) if expected else 100.0
        state = "complete" if done >= expected else ("partial (resumable)" if on_disk else "not started")
        rows.append(
            {
                "repo_id": i.variant.repo_id,
                "expected": expected,
                "on_disk": on_disk,
                "percent": pct,
                "state": state,
                "target": str(i.plan.target_dir),
            }
        )
    return pd.DataFrame(rows)


# ------------------------------------------------------------- versions/reports
def versions(registry: ModelRegistry, groups: Sequence[ModelGroup]) -> pd.DataFrame:
    """Every archived revision of every catalog repo (old revisions are never removed)."""
    rows = []
    for g in groups:
        for v in g.variants:
            for r in registry.find(v.repo_id):
                rows.append(
                    {
                        "repo_id": v.repo_id,
                        "revision": r.revision,
                        "is_catalog_revision": r.revision == v.revision_checked,
                        "status": r.status,
                        "size": human_size(r.size_bytes or 0),
                        "archived_at": r.archived_at,
                        "path": r.path,
                    }
                )
    return pd.DataFrame(
        rows, columns=["repo_id", "revision", "is_catalog_revision", "status", "size", "archived_at", "path"]
    )


def status_dataframe(registry: ModelRegistry, groups: Sequence[ModelGroup], cfg: AppConfig) -> pd.DataFrame:
    """Catalog joined with the registry: what is archived, verified, missing."""
    df = catalog_dataframe(groups, cfg)
    if df.empty:
        return df
    status, revision, on_disk, archived_at, path = [], [], [], [], []
    for repo in df["repo_id"]:
        records = registry.find(repo)
        latest = records[0] if records else None
        status.append(latest.status if latest else "not archived")
        revision.append(latest.revision[:12] if latest else None)
        size = folder_size(Path(latest.path)) if latest and latest.path else 0
        on_disk.append(round(size / GB, 2))
        archived_at.append(latest.archived_at if latest else None)
        path.append(latest.path if latest else None)
    return df.assign(
        archive_status=status, archived_revision=revision, on_disk_gb=on_disk, archived_at=archived_at, path=path
    )


def write_report(
    registry: ModelRegistry, groups: Sequence[ModelGroup], cfg: AppConfig, out_dir: Path
) -> dict[str, Path]:
    """Archiving report as CSV, Excel, JSON and Markdown."""
    out_dir.mkdir(parents=True, exist_ok=True)
    df = status_dataframe(registry, groups, cfg)
    stem = "abliterated_archive_report"
    paths = {k: out_dir / f"{stem}.{k}" for k in ("csv", "xlsx", "json", "md")}
    df.to_csv(paths["csv"], index=False)
    df.to_excel(paths["xlsx"], index=False, sheet_name="abliterated")
    paths["json"].write_text(
        json.dumps(
            {"generated_at": now_iso(), "rows": df.to_dict(orient="records")}, indent=2, ensure_ascii=False, default=str
        ),
        encoding="utf-8",
    )
    archived = df[df["archive_status"] == "complete"] if not df.empty else df
    lines = [
        "# Abliterated models — archive report",
        "",
        f"Generated (UTC): {now_iso()}",
        "",
        f"* Catalog repositories: {len(df)}",
        f"* Verified complete: {len(archived)}",
        f"* Catalog size (all repos): {round(float(df['size_gb'].sum()), 2) if not df.empty else 0} GB",
        f"* On disk: {round(float(df['on_disk_gb'].sum()), 2) if not df.empty else 0} GB",
        "",
        "| Family | Repository | Role | License | Size (GB) | Status | Revision |",
        "|---|---|---|---|---|---|---|",
    ]
    for r in df.itertuples():
        lines.append(
            f"| {r.family} | {r.repo_id} | {r.role} | {r.license} | {r.size_gb} | {r.archive_status} | "
            f"{r.archived_revision or '—'} |"
        )
    paths["md"].write_text("\n".join(lines) + "\n", encoding="utf-8")
    return paths
