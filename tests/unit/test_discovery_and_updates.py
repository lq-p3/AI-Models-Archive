from ai_archive.archive_manager import ArchiveManager, ArchiveRequest
from ai_archive.model_discovery import discover_new, evaluation_table, load_catalog, mac_fit, refresh
from ai_archive.storage_manager import GB
from ai_archive.update_checker import check_updates, write_report


def test_catalog_loads_and_is_well_formed(config) -> None:
    entries = load_catalog(config.catalog_path)
    assert len(entries) >= 25
    ids = [e.repo_id for e in entries]
    assert len(ids) == len(set(ids)), "duplicate repo ids in catalog"
    assert all(e.category in config.categories for e in entries)
    assert all(len(e.revision_checked) == 40 for e in entries), "every entry must record the verified commit"
    assert "Qwen/Qwen2.5-1.5B-Instruct-GGUF" in ids


def test_evaluation_table_sorted_by_priority(config) -> None:
    df = evaluation_table(load_catalog(config.catalog_path))
    assert df["Priority"].iloc[0] == "Critical" and df["Priority"].iloc[-1] == "Low"
    assert "Hugging Face URL" in df.columns


def test_mac_fit_thresholds() -> None:
    assert mac_fit(int(1 * GB), 8, 0.65) == "Good"
    assert mac_fit(int(4 * GB), 8, 0.65) == "Tight"
    assert mac_fit(int(15 * GB), 8, 0.65) == "No"


def test_refresh_reports_unavailable_and_sizes(config, backend) -> None:
    from ai_archive.model_discovery import CatalogEntry

    entries = [
        CatalogEntry("acme/Tiny-GGUF", "Acme", "Original-Models", "High", allow_patterns=["*q4_k_m.gguf"]),
        CatalogEntry("acme/gone", "Acme", "Original-Models", "Low"),
    ]
    df = refresh(entries, backend, config).set_index("repo_id")
    assert df.loc["acme/Tiny-GGUF", "availability"] == "OK"
    assert df.loc["acme/gone", "availability"] == "UNAVAILABLE"


def test_discover_new_excludes_known(backend) -> None:
    assert discover_new(backend, ["acme"], known={"acme/Tiny-GGUF"}).empty
    assert len(discover_new(backend, ["acme"], known=set())) == 1


def test_update_checker_detects_new_commit_and_keeps_old(config, backend, gguf_repo, registry, tmp_path) -> None:
    manager = ArchiveManager(config, backend, registry)
    req = ArchiveRequest("acme/Tiny-GGUF", "Original-Models", "Acme")
    first = manager.archive(req)
    assert check_updates(registry, backend)[0].kind == "up_to_date"

    gguf_repo.sha = "b" * 40
    gguf_repo.license = "mit"
    kinds = {f.kind for f in check_updates(registry, backend)}
    assert {"update_available", "license_changed"} <= kinds

    second = manager.archive(req)
    assert first.plan.target_dir.exists() and second.plan.target_dir != first.plan.target_dir
    assert len(registry.find("acme/Tiny-GGUF")) == 2

    del backend.repos["acme/Tiny-GGUF"]
    assert check_updates(registry, backend)[0].kind == "unavailable"
    report = write_report(check_updates(registry, backend), tmp_path)
    assert "unavailable" in report.read_text()
