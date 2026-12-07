"""Update monitoring for archived models.

For every archived model it detects:
* a newer commit on the Hub          -> ``update_available`` (old copy is kept)
* repo deleted / renamed / gated     -> ``unavailable`` / ``renamed`` / ``gated``
* license changes                    -> ``license_changed``
and writes a dated Markdown report to ``Reports/``.

Nothing is downloaded automatically. Archiving a new revision is a separate,
explicit ``archive`` call that writes to a new revision folder.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from .hub_client import GatedRepoAccessError, HubBackend, RepoUnavailableError
from .logging_setup import log_event
from .model_registry import ModelRegistry


@dataclass
class UpdateFinding:
    repo_id: str
    archived_revision: str
    kind: str
    detail: str
    live_revision: str | None = None


def check_updates(registry: ModelRegistry, backend: HubBackend) -> list[UpdateFinding]:
    findings: list[UpdateFinding] = []
    latest: dict[str, object] = {}
    for record in registry.search(sort_by="archived_at"):
        if record.repo_id in latest:  # older revision of a repo already checked
            continue
        latest[record.repo_id] = record
        try:
            snap = backend.snapshot(record.repo_id)
        except RepoUnavailableError as exc:
            findings.append(UpdateFinding(record.repo_id, record.revision, "unavailable", str(exc)))
            registry.log_event("unavailable", str(exc), record.repo_id)
            continue
        except GatedRepoAccessError as exc:
            findings.append(UpdateFinding(record.repo_id, record.revision, "gated", str(exc)))
            continue
        except Exception as exc:  # noqa: BLE001 - keep checking the others
            findings.append(UpdateFinding(record.repo_id, record.revision, "error", str(exc)))
            log_event(logging.ERROR, "update check failed", repo_id=record.repo_id, error=str(exc))
            continue

        if snap.repo_id != record.repo_id:
            findings.append(UpdateFinding(record.repo_id, record.revision, "renamed", f"now {snap.repo_id}", snap.sha))
        if snap.sha != record.revision:
            findings.append(
                UpdateFinding(record.repo_id, record.revision, "update_available", "new commit on main", snap.sha)
            )
        if record.license and snap.license and snap.license != record.license:
            findings.append(
                UpdateFinding(
                    record.repo_id, record.revision, "license_changed", f"{record.license} -> {snap.license}", snap.sha
                )
            )
        if not any(f.repo_id == record.repo_id for f in findings):
            findings.append(UpdateFinding(record.repo_id, record.revision, "up_to_date", "", snap.sha))
        if record.id is not None:
            registry.update_fields(record.id, last_checked=datetime.now(UTC).isoformat(timespec="seconds"))
    return findings


def write_report(findings: list[UpdateFinding], reports_dir: Path) -> Path:
    reports_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y-%m-%d")
    path = reports_dir / f"update_report_{stamp}.md"
    counts: dict[str, int] = {}
    for f in findings:
        counts[f.kind] = counts.get(f.kind, 0) + 1
    lines = [
        f"# Update report — {stamp}",
        "",
        "Summary: " + (", ".join(f"{k}: {v}" for k, v in sorted(counts.items())) or "no archived models"),
        "",
        "| Model | Finding | Archived revision | Live revision | Detail |",
        "|---|---|---|---|---|",
    ]
    lines += [
        f"| {f.repo_id} | {f.kind} | `{f.archived_revision[:12]}` | `{(f.live_revision or '')[:12]}` | {f.detail} |"
        for f in findings
    ]
    lines += [
        "",
        "Archived copies are never replaced. To keep a new revision run:",
        "`python -m ai_archive archive <repo_id> --category <Category> --family <Family>`",
    ]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path
