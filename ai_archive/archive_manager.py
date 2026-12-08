"""Archive engine: plan -> storage check -> download -> verify -> document -> register.

Safety rules enforced here
--------------------------
* Downloads are pinned to a commit SHA, never a moving branch.
* Repository code (``*.py``) is downloaded as plain files only for the record
  and is never imported or executed; ``trust_remote_code`` is never used.
* Nothing is deleted. A new revision goes into a new folder.
* Gated repos are not bypassed: they fail with a clear message.
"""

from __future__ import annotations

import fnmatch
import functools
import json
import logging
from collections.abc import Sequence
from dataclasses import asdict, dataclass, field
from pathlib import Path

from . import __version__
from .config import AppConfig
from .hub_client import HubBackend, RepoSnapshot, with_retries
from .integrity_checker import (
    FileCheck,
    RemoteFile,
    find_incomplete_downloads,
    is_healthy,
    summarize,
    verify_model_dir,
    write_sha256_file,
)
from .logging_setup import log_event
from .model_registry import ModelRecord, ModelRegistry, now_iso
from .storage_manager import StorageManager, StoragePlan, human_size

WEIGHT_EXTENSIONS = (".gguf", ".safetensors", ".bin", ".pt", ".pth", ".onnx", ".pte", ".mlmodelc.zip")


@dataclass
class ArchiveRequest:
    repo_id: str
    category: str
    family: str
    revision: str | None = None
    allow_patterns: list[str] = field(default_factory=list)  # empty = whole repo
    ignore_patterns: list[str] = field(default_factory=list)
    priority: str | None = None
    notes: str | None = None
    dry_run: bool = False
    developer_layout: bool = False  # <Category>/<Family>/<Developer>/<repo>/<rev>


@dataclass
class ArchivePlan:
    request: ArchiveRequest
    snapshot: RepoSnapshot
    target_dir: Path
    selected: list[RemoteFile]
    already_present: list[RemoteFile]
    storage: StoragePlan
    warnings: list[str] = field(default_factory=list)
    corrupted: list[RemoteFile] = field(default_factory=list)  # re-fetched with force_download

    @property
    def to_download(self) -> list[RemoteFile]:
        present = {f.path for f in self.already_present}
        return [f for f in self.selected if f.path not in present]

    @property
    def selected_bytes(self) -> int:
        return sum(f.size or 0 for f in self.selected)

    @property
    def download_bytes(self) -> int:
        return sum(f.size or 0 for f in self.to_download)

    def describe(self) -> str:
        s = self.snapshot
        lines = [
            f"Repository : {s.repo_id}",
            f"Revision   : {s.sha}",
            f"License    : {s.license or 'unknown'}   Gated: {s.gated or 'no'}",
            f"Target     : {self.target_dir}",
            f"Files      : {len(self.selected)} selected ({human_size(self.selected_bytes)}), "
            f"{len(self.already_present)} already present, {len(self.to_download)} to download "
            f"({human_size(self.download_bytes)})",
            "",
            self.storage.summary(),
        ]
        lines += [f"WARNING: {w}" for w in self.warnings]
        return "\n".join(lines)


@dataclass
class ArchiveResult:
    plan: ArchivePlan
    checks: list[FileCheck]
    model_id: int | None
    status: str

    @property
    def healthy(self) -> bool:
        return is_healthy(self.checks)


def matches_any(path: str, patterns: Sequence[str]) -> bool:
    name = path.rsplit("/", 1)[-1]
    return any(fnmatch.fnmatch(path, p) or fnmatch.fnmatch(name, p) for p in patterns)


def select_files(
    files: Sequence[RemoteFile],
    allow: Sequence[str],
    ignore: Sequence[str],
    always_include: Sequence[str],
) -> list[RemoteFile]:
    """Pick files to archive.

    * No ``allow`` patterns -> the whole repository.
    * With ``allow`` patterns -> matching files plus documentation/config/tokenizer
      files (``always_include``) so each archived model stays usable and licensed.
    * ``ignore`` always wins.
    """
    chosen = []
    for f in files:
        if ignore and matches_any(f.path, ignore):
            continue
        if not allow or matches_any(f.path, allow) or matches_any(f.path, always_include):
            chosen.append(f)
    return chosen


def present_files(target_dir: Path, files: Sequence[RemoteFile]) -> list[RemoteFile]:
    """Files that already exist locally with the exact expected size."""
    found = []
    for f in files:
        path = target_dir / f.path
        if path.is_file() and (f.size is None or path.stat().st_size == f.size):
            found.append(f)
    return found


def requirements_hint(snapshot: RepoSnapshot, target_dir: Path) -> str | None:
    """Runtime requirements we can state reliably, else ``None``."""
    lines: list[str] = []
    config = target_dir / "config.json"
    if config.exists():
        try:
            version = json.loads(config.read_text(encoding="utf-8")).get("transformers_version")
        except (json.JSONDecodeError, UnicodeDecodeError):
            version = None
        if version:
            lines.append(f"transformers>={version}  # from config.json 'transformers_version'")
    if any(f.path.endswith(".safetensors") for f in snapshot.files):
        lines.append("safetensors")
    if snapshot.library_name == "sentence-transformers":
        lines.append("sentence-transformers")
    if any(f.path.endswith(".gguf") for f in snapshot.files):
        lines.append("# GGUF: run with llama.cpp (llama-cli / llama-server), Ollama, or llama-cpp-python")
    if not lines:
        return None
    return "# Source: repository metadata. Pin exact versions when you build a runtime.\n" + "\n".join(lines) + "\n"


class ArchiveManager:
    def __init__(self, config: AppConfig, backend: HubBackend, registry: ModelRegistry) -> None:
        self.config = config
        self.backend = backend
        self.registry = registry
        self.storage = StorageManager(config)

    # ------------------------------------------------------------------ plan
    def plan(self, request: ArchiveRequest) -> ArchivePlan:
        dl = self.config.download
        snapshot = with_retries(
            lambda: self.backend.snapshot(request.repo_id, request.revision),
            dl.max_retries,
            dl.backoff_seconds,
        )
        target = self.storage.model_dir(
            request.category, request.family, snapshot.repo_id, snapshot.sha, request.developer_layout
        )
        selected = select_files(snapshot.files, request.allow_patterns, request.ignore_patterns, dl.always_include)
        present = present_files(target, selected)
        bad = self._known_bad_files(snapshot.repo_id, snapshot.sha)
        corrupted = [f for f in present if f.path in bad]
        present = [f for f in present if f.path not in bad]
        to_download = sum(f.size or 0 for f in selected if f not in present)
        plan = ArchivePlan(request, snapshot, target, selected, present, self.storage.plan(to_download))
        plan.corrupted = corrupted
        if corrupted:
            plan.warnings.append(f"{len(corrupted)} file(s) failed verification earlier and will be re-downloaded.")

        if snapshot.repo_id != request.repo_id:
            plan.warnings.append(f"Repo was renamed: {request.repo_id} -> {snapshot.repo_id}")
        if snapshot.code_files:
            plan.warnings.append(
                f"Repo ships Python code ({', '.join(snapshot.code_files)}). It is archived as files only "
                "and never executed. Loading it with transformers needs trust_remote_code=True: "
                "review the code first (see SECURITY.md)."
            )
        if snapshot.gated:
            plan.warnings.append(f"Gated repo ({snapshot.gated}): needs a logged-in account that accepted the license.")
        if not snapshot.license:
            plan.warnings.append("No license found in metadata: check the model card before using it.")
        if not any(f.path.endswith(WEIGHT_EXTENSIONS) for f in selected):
            plan.warnings.append("Selection contains no weight files.")
        if request.allow_patterns and not any(matches_any(f.path, request.allow_patterns) for f in selected):
            plan.warnings.append("allow_patterns matched no files: check the file names in the repo.")
        log_event(
            logging.INFO,
            "plan",
            repo_id=snapshot.repo_id,
            revision=snapshot.sha,
            download_bytes=plan.download_bytes,
            storage_ok=plan.storage.ok,
        )
        return plan

    def _known_bad_files(self, repo_id: str, revision: str) -> set[str]:
        """Files recorded as corrupted for this exact revision (same size but wrong hash)."""
        bad_status = {"hash_mismatch", "size_mismatch", "missing"}
        bad: set[str] = set()
        for record in self.registry.find(repo_id, revision):
            if record.id is not None:
                bad |= {f["path"] for f in self.registry.files(record.id) if f["status"] in bad_status}
        return bad

    # --------------------------------------------------------------- archive
    def archive(self, request: ArchiveRequest, force: bool = False) -> ArchiveResult:
        """Run the full pipeline. ``force`` skips only the per-run size limit, never free space."""
        plan = self.plan(request)
        if request.dry_run:
            return ArchiveResult(plan, [], None, "planned")

        blocking = [r for r in plan.storage.reasons if not (force and "per-run limit" in r)]
        if blocking:
            log_event(logging.ERROR, "storage check failed", repo_id=plan.snapshot.repo_id, reasons=blocking)
            raise RuntimeError("Storage check failed:\n" + "\n".join(blocking))

        record = self._record(plan, status="downloading")
        model_id = self.registry.upsert(record)
        self.registry.log_event("download_started", f"{len(plan.to_download)} files", plan.snapshot.repo_id)
        plan.target_dir.mkdir(parents=True, exist_ok=True)

        dl = self.config.download
        corrupted = sorted(f.path for f in plan.corrupted)
        fresh = [f.path for f in plan.to_download if f.path not in corrupted]

        def fetch(files: list[str], force: bool) -> None:
            self.backend.download(
                plan.snapshot.repo_id, plan.snapshot.sha, plan.target_dir, files, dl.max_workers, force
            )

        try:
            for batch, force in ((fresh, False), (corrupted, True)):
                if batch:
                    with_retries(functools.partial(fetch, batch, force), dl.max_retries, dl.backoff_seconds)
        except Exception as exc:
            self.registry.update_status(model_id, "failed")
            self.registry.log_event("download_failed", str(exc), plan.snapshot.repo_id)
            log_event(logging.ERROR, "download failed", repo_id=plan.snapshot.repo_id, error=str(exc))
            raise

        return self.finalize(plan, model_id)

    def finalize(self, plan: ArchivePlan, model_id: int) -> ArchiveResult:
        """Verify files, write metadata documents and update the registry."""
        checks = verify_model_dir(plan.target_dir, plan.selected)
        incomplete = find_incomplete_downloads(plan.target_dir)
        healthy = is_healthy(checks) and not incomplete
        status = "complete" if healthy else "corrupted"
        integrity = json.dumps(summarize(checks))

        self.write_documents(plan, checks)
        size = sum(c.size or 0 for c in checks)
        self.registry.update_fields(model_id, size_bytes=size, file_count=len(checks), archived_at=now_iso())
        self.registry.set_files(model_id, checks)
        self.registry.update_status(model_id, status, integrity)
        self.registry.log_event("archived" if healthy else "integrity_failed", integrity, plan.snapshot.repo_id)
        level = logging.INFO if healthy else logging.ERROR
        log_event(
            level,
            f"archive {status}",
            repo_id=plan.snapshot.repo_id,
            integrity=summarize(checks),
            incomplete=[str(p) for p in incomplete],
        )
        return ArchiveResult(plan, checks, model_id, status)

    def adopt(self, request: ArchiveRequest, existing_dir: Path) -> ArchiveResult:
        """Register a folder that was downloaded before this system existed.

        The folder is verified in place and is **not** moved or renamed.
        """
        plan = self.plan(request)
        plan.target_dir = existing_dir
        plan.already_present = present_files(existing_dir, plan.selected)
        record = self._record(plan, status="downloading")
        model_id = self.registry.upsert(record)
        self.registry.log_event("adopted", f"existing folder {existing_dir}", plan.snapshot.repo_id)
        return self.finalize(plan, model_id)

    # ------------------------------------------------------------- documents
    def _record(self, plan: ArchivePlan, status: str) -> ModelRecord:
        s, r = plan.snapshot, plan.request
        return ModelRecord(
            repo_id=s.repo_id,
            revision=s.sha,
            category=r.category,
            family=r.family,
            path=str(plan.target_dir),
            license=s.license,
            pipeline_tag=s.pipeline_tag,
            library_name=s.library_name,
            base_model=s.base_model,
            parameters=s.parameters,
            status=status,
            priority=r.priority,
            gated=s.gated,
            source_url=s.url,
            notes=r.notes,
        )

    def write_documents(self, plan: ArchivePlan, checks: Sequence[FileCheck]) -> None:
        target, s = plan.target_dir, plan.snapshot
        archived_at = now_iso()
        write_sha256_file(target, checks)

        manifest = {
            "repo_id": s.repo_id,
            "revision": s.sha,
            "generated_at": archived_at,
            "files": [c.to_dict() for c in checks],
            "remote_files_not_archived": [f.path for f in s.files if f not in plan.selected],
        }
        (target / "MANIFEST.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")

        info = {
            "repo_id": s.repo_id,
            "requested_repo_id": plan.request.repo_id,
            "source_url": s.url,
            "revision": s.sha,
            "license": s.license,
            "gated": s.gated,
            "category": plan.request.category,
            "family": plan.request.family,
            "priority": plan.request.priority,
            "pipeline_tag": s.pipeline_tag,
            "library_name": s.library_name,
            "base_model": s.base_model,
            "parameters": s.parameters,
            "hub_created_at": s.created_at,
            "hub_last_modified": s.last_modified,
            "downloads_at_archive": s.downloads,
            "likes_at_archive": s.likes,
            "allow_patterns": plan.request.allow_patterns,
            "ignore_patterns": plan.request.ignore_patterns,
            "code_files_not_executed": s.code_files,
            "archived_at": archived_at,
            "archiver_version": __version__,
            "integrity": summarize(checks),
            "size_bytes": sum(c.size or 0 for c in checks),
        }
        (target / "ARCHIVE_INFO.json").write_text(json.dumps(info, indent=2, ensure_ascii=False), encoding="utf-8")

        reqs = requirements_hint(s, target)
        if reqs:
            (target / "REQUIREMENTS.txt").write_text(reqs, encoding="utf-8")

        (target / "MODEL_INFO.md").write_text(self._model_info_md(plan, checks, archived_at), encoding="utf-8")

    @staticmethod
    def _model_info_md(plan: ArchivePlan, checks: Sequence[FileCheck], archived_at: str) -> str:
        s = plan.snapshot
        rows = "\n".join(
            f"| `{c.path}` | {human_size(c.size or 0)} | {c.status.value} |"
            for c in sorted(checks, key=lambda c: c.path)
        )
        code = ", ".join(f"`{p}`" for p in s.code_files) or "none"
        return f"""# {s.repo_id}

| Field | Value |
|---|---|
| Source | {s.url} |
| Revision (commit) | `{s.sha}` |
| License | {s.license or "unknown — read the model card"} |
| Gated | {s.gated or "no"} |
| Category / family | {plan.request.category} / {plan.request.family} |
| Task | {s.pipeline_tag or "n/a"} |
| Library | {s.library_name or "n/a"} |
| Base model | {s.base_model or "n/a"} |
| Parameters | {s.parameters or "n/a"} |
| Archived at (UTC) | {archived_at} |
| Repository code (never executed) | {code} |

## Files

| File | Size | Integrity |
|---|---|---|
{rows}

## Verify offline

```bash
cd "<this folder>" && sha256sum -c SHA256.txt
```

The license and model card of the original repository are kept in this folder
(`LICENSE*`, `README.md`). Their terms apply to any use of these weights.
"""

    # ---------------------------------------------------------------- verify
    def reverify(self, model_id: int) -> list[FileCheck]:
        """Re-hash an archived model against its stored MANIFEST (offline)."""
        record = self.registry.get(model_id)
        if record is None:
            raise KeyError(model_id)
        target = Path(record.path)
        manifest = json.loads((target / "MANIFEST.json").read_text(encoding="utf-8"))
        expected = [
            RemoteFile(
                f["path"],
                f["expected_size"] if f["expected_size"] is not None else f["size"],
                f["expected_sha256"] or f["sha256"],
            )
            for f in manifest["files"]
        ]
        checks = verify_model_dir(target, expected)
        status = "complete" if is_healthy(checks) else "corrupted"
        self.registry.set_files(model_id, checks)
        self.registry.update_status(model_id, status, json.dumps(summarize(checks)))
        self.registry.log_event("reverified", status, record.repo_id)
        return checks


def plan_to_dict(plan: ArchivePlan) -> dict[str, object]:
    return {
        "repo_id": plan.snapshot.repo_id,
        "revision": plan.snapshot.sha,
        "target_dir": str(plan.target_dir),
        "selected": [asdict(f) for f in plan.selected],
        "download_bytes": plan.download_bytes,
        "storage_ok": plan.storage.ok,
        "storage_reasons": plan.storage.reasons,
        "warnings": plan.warnings,
    }
