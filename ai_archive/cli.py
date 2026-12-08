"""Command-line interface: ``python -m ai_archive <command>``.

Commands
--------
init            create the folder structure (never deletes)
plan            show files, sizes and storage decision — downloads nothing
archive         plan + download + verify + document + register
adopt           register an existing folder in place (no move, no re-download)
verify          re-hash archived models offline
duplicates      find identical large files across the archive
discover        catalog evaluation table, optional live refresh / new models
check-updates   compare archived revisions with the Hub, write a report
export          registry -> CSV / Excel / JSON
status          disk usage + registry summary
abliterated     discover | verify | compare | plan | archive | progress | versions | report
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

import pandas as pd

from . import abliterated as ab
from .archive_manager import ArchiveManager, ArchiveRequest
from .config import AppConfig, load_config
from .hub_client import HfHubBackend
from .integrity_checker import find_duplicates, local_files, summarize
from .logging_setup import setup_logging
from .model_discovery import discover_new, load_catalog, refresh, write_evaluation_report
from .model_registry import ModelRegistry
from .storage_manager import StorageManager, human_size
from .update_checker import check_updates, write_report


def _backend() -> HfHubBackend:
    # Token is optional (public repos). Read from env / Colab secret, never from argv.
    return HfHubBackend(token=os.environ.get("HF_TOKEN") or None)


def _manager(cfg: AppConfig) -> ArchiveManager:
    return ArchiveManager(cfg, _backend(), ModelRegistry(cfg.registry_path))


def _request(args: argparse.Namespace) -> ArchiveRequest:
    return ArchiveRequest(
        repo_id=args.repo_id,
        category=args.category,
        family=args.family,
        revision=args.revision,
        allow_patterns=args.include or [],
        ignore_patterns=args.exclude or [],
        priority=args.priority,
        notes=args.notes,
    )


def cmd_init(cfg: AppConfig, _: argparse.Namespace) -> int:
    created = StorageManager(cfg).ensure_structure()
    ModelRegistry(cfg.registry_path)
    print(f"Archive root: {cfg.archive_root}")
    print("Created:" if created else "All folders already exist.")
    for p in created:
        print(f"  + {p.name}")
    return 0


def cmd_plan(cfg: AppConfig, args: argparse.Namespace) -> int:
    plan = _manager(cfg).plan(_request(args))
    print(plan.describe())
    print("\nFiles:")
    for f in plan.selected:
        mark = "=" if f in plan.already_present else "+"
        print(f"  {mark} {f.path:70s} {human_size(f.size or 0):>10}")
    return 0 if plan.storage.ok else 2


def cmd_archive(cfg: AppConfig, args: argparse.Namespace) -> int:
    manager = _manager(cfg)
    request = _request(args)
    plan = manager.plan(request)
    print(plan.describe())
    if not args.yes:
        answer = input(f"\nDownload {human_size(plan.download_bytes)}? [y/N] ").strip().lower()
        if answer != "y":
            print("Cancelled.")
            return 1
    result = manager.archive(request, force=args.force)
    print(f"\nStatus: {result.status}  integrity={summarize(result.checks)}")
    print(f"Folder: {result.plan.target_dir}")
    return 0 if result.healthy else 3


def cmd_adopt(cfg: AppConfig, args: argparse.Namespace) -> int:
    folder = Path(args.path)
    if not folder.is_dir():
        print(f"Not a folder: {folder}", file=sys.stderr)
        return 1
    result = _manager(cfg).adopt(_request(args), folder)
    print(f"Adopted {result.plan.snapshot.repo_id}@{result.plan.snapshot.sha[:12]} -> {result.status}")
    for c in result.checks:
        print(f"  {c.status.value:14s} {c.path}")
    return 0 if result.healthy else 3


def cmd_verify(cfg: AppConfig, args: argparse.Namespace) -> int:
    manager = _manager(cfg)
    records = manager.registry.search(text=args.repo_id or "")
    failures = 0
    for record in records:
        checks = manager.reverify(record.id)  # type: ignore[arg-type]
        counts = summarize(checks)
        bad = sum(v for k, v in counts.items() if k not in {"ok", "unverified"})
        failures += bad
        print(f"{'OK ' if not bad else 'BAD'} {record.repo_id}@{record.revision[:12]} {counts}")
    return 0 if failures == 0 else 3


def cmd_duplicates(cfg: AppConfig, _: argparse.Namespace) -> int:
    files = local_files(cfg.archive_root)
    dups = find_duplicates(files)
    if not dups:
        print("No duplicate files (>= 1 MB) found.")
    for digest, paths in dups.items():
        print(f"{digest[:16]}  {human_size(paths[0].stat().st_size)}")
        for p in paths:
            print(f"    {p}")
    print("\nNothing was deleted. Review and remove duplicates manually if you want.")
    return 0


def cmd_discover(cfg: AppConfig, args: argparse.Namespace) -> int:
    entries = load_catalog(cfg.catalog_path)
    paths = write_evaluation_report(entries, cfg.reports_dir)
    print(f"Catalog: {len(entries)} models. Evaluation table -> {paths['xlsx']}")
    if args.refresh:
        df = refresh(entries, _backend(), cfg)
        out = cfg.reports_dir / "model_live_refresh.csv"
        df.to_csv(out, index=False)
        print(df.to_string(index=False))
        print(f"\nLive refresh -> {out}")
    if args.new:
        known = {e.repo_id for e in entries}
        df = discover_new(_backend(), list(cfg.tracked_authors), known)
        out = cfg.reports_dir / "new_models.csv"
        df.to_csv(out, index=False)
        print(f"{len(df)} candidate repos not in the catalog -> {out}")
    return 0


def cmd_check_updates(cfg: AppConfig, _: argparse.Namespace) -> int:
    registry = ModelRegistry(cfg.registry_path)
    findings = check_updates(registry, _backend())
    path = write_report(findings, cfg.reports_dir)
    for f in findings:
        print(f"{f.kind:17s} {f.repo_id}")
    print(f"\nReport -> {path}")
    return 0


def cmd_export(cfg: AppConfig, _: argparse.Namespace) -> int:
    paths = ModelRegistry(cfg.registry_path).export(cfg.archive_root / "Model-Registry")
    for kind, path in paths.items():
        print(f"{kind:5s} -> {path}")
    return 0


def cmd_status(cfg: AppConfig, _: argparse.Namespace) -> int:
    disk = StorageManager(cfg).status()
    stats = ModelRegistry(cfg.registry_path).stats()
    print(f"Archive : {cfg.archive_root}")
    print(f"Disk    : {human_size(disk.free_bytes)} free of {human_size(disk.total_bytes)} ({disk.source})")
    planned = stats["by_status"].get("planned", 0)
    print(f"Models  : {stats['count'] - planned} archived/registered, {planned} planned (catalog)")
    print(f"Size    : {human_size(stats['total_bytes'])}")
    print(f"Status  : {json.dumps(stats['by_status'])}")
    return 0


def cmd_abliterated(cfg: AppConfig, args: argparse.Namespace) -> int:
    groups = ab.load_abliterated_catalog(cfg.abliterated.catalog_path, cfg.abliterated.families)
    registry = ModelRegistry(cfg.registry_path)
    reports = cfg.reports_dir
    action = args.action

    if action == "discover":
        known = {v.repo_id for g in groups for v in g.variants}
        df = ab.discover(_backend(), cfg, args.family or None, known, args.query or "")
        reports.mkdir(parents=True, exist_ok=True)
        out = reports / "abliterated_discovery.csv"
        df.to_csv(out, index=False)
        print(df.to_string(index=False) if not df.empty else "No results.")
        print(f"\n{len(df)} candidates -> {out}\nCandidates are not archived until verified and added to the catalog.")
        return 0

    selection = ab.select(groups, args.group or (), args.role or ab.ROLES, args.family or ())
    if action == "compare":
        chosen = {g.id for g, _ in selection}
        print(ab.comparison_dataframe([g for g in groups if g.id in chosen]).to_string(index=False))
        return 0
    if action == "verify":
        backend = _backend()
        rows = [ab.verify_repo(backend, v.repo_id, v) for _, v in selection]
        df = pd.DataFrame(rows)
        reports.mkdir(parents=True, exist_ok=True)
        df.to_csv(reports / "abliterated_verify.csv", index=False)
        print(df.to_string(index=False))
        return 0 if (df["availability"] == "OK").all() else 1
    if action == "versions":
        print(ab.versions(registry, groups).to_string(index=False))
        return 0
    if action == "report":
        for kind, path in ab.write_report(registry, groups, cfg, reports).items():
            print(f"{kind:5s} -> {path}")
        return 0

    archiver = ab.AbliteratedArchiver(cfg, _backend(), registry)
    batch = archiver.plan(selection, latest=args.latest)
    print(batch.table().to_string(index=False))
    print()
    print(batch.describe())
    if action == "plan":
        return 0 if batch.storage.ok else 2
    if action == "progress":
        print(ab.progress(batch).to_string(index=False))
        return 0
    # action == "archive"
    try:
        results = archiver.archive(
            batch, args.approve_gb, progress=lambda n, total, repo: print(f"[{n}/{total}] {repo}", flush=True)
        )
    except ab.ApprovalRequired as exc:
        print(f"\nNot started: {exc}")
        return 3
    for r in results:
        print(f"{r.status:10s} {r.repo_id}  {r.integrity or ''} {r.error or ''}")
    ab.write_report(registry, groups, cfg, reports)
    return 0 if all(r.status in ("complete", "skipped") for r in results) else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="ai_archive", description="AI Models Archive System")
    parser.add_argument("--config", default="config.yaml")
    sub = parser.add_subparsers(dest="command", required=True)

    def repo_args(p: argparse.ArgumentParser) -> None:
        p.add_argument("repo_id")
        p.add_argument("--category", required=True)
        p.add_argument("--family", required=True)
        p.add_argument("--revision", help="commit SHA / tag / branch to pin (default: current main)")
        p.add_argument("--include", nargs="*", help="glob patterns, e.g. '*Q4_K_M.gguf'")
        p.add_argument("--exclude", nargs="*")
        p.add_argument("--priority", choices=["Critical", "High", "Medium", "Low"])
        p.add_argument("--notes")

    sub.add_parser("init")
    repo_args(sub.add_parser("plan"))
    p = sub.add_parser("archive")
    repo_args(p)
    p.add_argument("--yes", action="store_true", help="skip the confirmation prompt")
    p.add_argument("--force", action="store_true", help="allow exceeding the per-run size limit (never free space)")
    p = sub.add_parser("adopt")
    repo_args(p)
    p.add_argument("--path", required=True)
    p = sub.add_parser("verify")
    p.add_argument("repo_id", nargs="?")
    sub.add_parser("duplicates")
    p = sub.add_parser("discover")
    p.add_argument("--refresh", action="store_true", help="fetch live metadata and exact sizes")
    p.add_argument("--new", action="store_true", help="list new repos from tracked authors")
    sub.add_parser("check-updates")
    sub.add_parser("export")
    sub.add_parser("status")
    p = sub.add_parser("abliterated", help="abliterated models: discovery and full-repository archiving")
    p.add_argument(
        "action", choices=["discover", "verify", "compare", "plan", "archive", "progress", "versions", "report"]
    )
    p.add_argument("--group", action="append", help="catalog group id (repeatable), default: all")
    p.add_argument("--family", action="append", help="Qwen, Llama, DeepSeek, Gemma, Mistral, Phi (repeatable)")
    p.add_argument("--role", action="append", choices=list(ab.ROLES), help="weights and/or gguf, default: both")
    p.add_argument("--latest", action="store_true", help="archive current main instead of the verified commit")
    p.add_argument("--approve-gb", type=float, help="approve the exact download size shown by `plan`")
    p.add_argument("--query", help="extra search words for discover")
    return parser


COMMANDS = {
    "init": cmd_init,
    "plan": cmd_plan,
    "archive": cmd_archive,
    "adopt": cmd_adopt,
    "verify": cmd_verify,
    "duplicates": cmd_duplicates,
    "discover": cmd_discover,
    "check-updates": cmd_check_updates,
    "export": cmd_export,
    "status": cmd_status,
    "abliterated": cmd_abliterated,
}


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    cfg = load_config(args.config)
    setup_logging(cfg.logs_dir if cfg.archive_root.exists() else None)
    return COMMANDS[args.command](cfg, args)
