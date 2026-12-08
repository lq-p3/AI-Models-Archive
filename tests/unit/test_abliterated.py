"""Abliterated models: classification, catalog, discovery, approval-gated full-repo archiving."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pytest

from ai_archive import abliterated as ab
from ai_archive.config import AppConfig, StorageConfig, load_config
from ai_archive.model_registry import ModelRegistry
from tests.conftest import FakeBackend, FakeRepo

ROOT = Path(__file__).resolve().parents[2]

WEIGHTS_FILES = {
    "README.md": b"# abliterated card\n",
    "LICENSE": b"MIT License\n",
    "config.json": b'{"transformers_version": "4.51.0"}',
    "tokenizer.json": b"{}",
    "model-00001-of-00002.safetensors": b"S" * 5000,
    "model-00002-of-00002.safetensors": b"T" * 3000,
    "modeling_custom.py": b"raise SystemExit('must never run')\n",
}
GGUF_FILES = {
    "README.md": b"# gguf card\n",
    "m.Q4_K_M.gguf": b"GGUF" + b"\x04" * 2000,
    "m.Q8_0.gguf": b"GGUF" + b"\x08" * 4000,
    "m.f16.gguf": b"GGUF" + b"\x10" * 6000,
}


def _variant(repo: FakeRepo, role: str) -> ab.Variant:
    return ab.Variant(
        repo_id=repo.repo_id,
        role=role,
        developer=repo.repo_id.split("/")[0],
        files={k: len(v) for k, v in repo.content.items()},
        license="mit",
        base_model="acme/Tiny-Instruct",
        revision_checked=repo.sha,
    )


@pytest.fixture
def repos() -> tuple[FakeRepo, FakeRepo]:
    w = FakeRepo("huihui-ai/Tiny-Qwen-abliterated", "b" * 40, dict(WEIGHTS_FILES), license="mit")
    q = FakeRepo("mradermacher/Tiny-Qwen-abliterated-GGUF", "c" * 40, dict(GGUF_FILES), license="mit")
    return w, q


@pytest.fixture
def group(repos: tuple[FakeRepo, FakeRepo]) -> ab.ModelGroup:
    w, q = repos
    return ab.ModelGroup(
        id="tiny-qwen",
        family="Qwen",
        params="0.1B",
        original=ab.OriginalModel("acme/Tiny-Instruct", "Acme", "mit", False, "d" * 40, 8000),
        variants=[_variant(w, "weights"), _variant(q, "gguf")],
    )


@pytest.fixture
def ab_backend(repos: tuple[FakeRepo, FakeRepo]) -> FakeBackend:
    return FakeBackend(*repos)


@pytest.fixture
def archiver(config: AppConfig, ab_backend: FakeBackend, registry: ModelRegistry) -> ab.AbliteratedArchiver:
    return ab.AbliteratedArchiver(config, ab_backend, registry)


# ---------------------------------------------------------------- classification
@pytest.mark.parametrize(
    ("repo", "family"),
    [
        ("huihui-ai/DeepSeek-R1-Distill-Qwen-7B-abliterated-v2", "DeepSeek"),
        ("huihui-ai/Huihui-Qwen3-8B-abliterated-v2", "Qwen"),
        ("mlabonne/Meta-Llama-3.1-8B-Instruct-abliterated", "Llama"),
        ("mlabonne/gemma-3-4b-it-abliterated-v2", "Gemma"),
        ("huihui-ai/Huihui-Mistral-Small-3.2-24B-Instruct-2506-abliterated", "Mistral"),
        ("failspy/Phi-3-mini-128k-instruct-abliterated-v3", "Phi"),
        ("mradermacher/Phi4-abliterated-GGUF", "Phi"),
        ("someone/LFM2.5-2.6B-UNCENSORED-ABLITERATED-PHILADELPHIA-CLASS", None),
        ("someone/dolphin-abliterated", None),
    ],
)
def test_classify_family(repo: str, family: str | None) -> None:
    assert ab.classify_family(repo) == family


@pytest.mark.parametrize(
    ("name", "level"),
    [
        ("x.Q4_K_M.gguf", "Q4_K_M"),
        ("x.IQ4_XS.gguf", "IQ4_XS"),
        ("gemma-3-4b-it-abliterated-v2.q8_0.gguf", "Q8_0"),
        ("meta-llama-3.1-8b-instruct-abliterated.bf16.gguf", "BF16"),
        ("Phi-3-mini-128k-instruct-abliterated-v3_q4.gguf", "Q4"),
        ("M.mmproj-f16.gguf", "MMPROJ-F16"),
        ("model.safetensors", None),
    ],
)
def test_quant_level(name: str, level: str | None) -> None:
    assert ab.quant_level(name) == level


def test_trust_tier_and_file_kind() -> None:
    assert ab.trust_tier("MLabonne/x", ["mlabonne"], ["bartowski"]) == "trusted-abliterator"
    assert ab.trust_tier("bartowski/x", ["mlabonne"], ["bartowski"]) == "trusted-quantizer"
    assert ab.trust_tier("random/x", ["mlabonne"], ["bartowski"]) == "community-unverified"
    assert ab.file_kind("LICENSE") == "license"
    assert ab.file_kind("modeling_phi3.py") == "code"
    assert ab.file_kind("tekken.json") == "tokenizer"
    assert ab.file_kind("model.safetensors.index.json") == "weights"


# ----------------------------------------------------------------------- catalog
def test_real_catalog_is_complete_and_consistent() -> None:
    cfg = load_config(ROOT / "config.yaml")
    groups = ab.load_abliterated_catalog(cfg.abliterated.catalog_path, cfg.abliterated.families)
    assert {g.family for g in groups} == set(cfg.abliterated.families)
    for g in groups:
        assert {v.role for v in g.variants} == {"weights", "gguf"}, g.id
        for v in g.variants:
            assert len(v.revision_checked) == 40 and int(v.revision_checked, 16) >= 0
            assert v.total_bytes > 0 and all(size > 0 for size in v.files.values())
            assert any(p.lower().startswith("readme") for p in v.files), v.repo_id
        assert g.variant("gguf") and g.variant("gguf").quant_levels  # type: ignore[union-attr]
    phi = next(g for g in groups if g.family == "Phi").variant("weights")
    assert phi and phi.code_files == ["configuration_phi3.py", "modeling_phi3.py"]


def test_catalog_rejects_duplicates_and_bad_roles(tmp_path: Path) -> None:
    base = {"id": "g", "family": "Qwen", "original": {"repo_id": "a/b", "developer": "a"}}
    variant = {"repo_id": "x/y", "role": "weights", "developer": "x", "files": {"a": 1}}
    path = tmp_path / "c.yaml"
    path.write_text(json.dumps({"groups": [{**base, "variants": [variant, variant]}]}))
    with pytest.raises(ValueError, match="twice"):
        ab.load_abliterated_catalog(path)
    path.write_text(json.dumps({"groups": [{**base, "variants": [{**variant, "role": "lora"}]}]}))
    with pytest.raises(ValueError, match="role"):
        ab.load_abliterated_catalog(path)
    path.write_text(json.dumps({"groups": [{**base, "family": "Falcon", "variants": []}]}))
    with pytest.raises(ValueError, match="family"):
        ab.load_abliterated_catalog(path, ["Qwen"])


def test_select_and_comparison(group: ab.ModelGroup) -> None:
    assert len(ab.select([group])) == 2
    assert [v.role for _, v in ab.select([group], roles=["gguf"])] == ["gguf"]
    with pytest.raises(KeyError):
        ab.select([group], group_ids=["nope"])
    row = ab.comparison_dataframe([group]).iloc[0]
    assert row["original"] == "acme/Tiny-Instruct" and row["gguf_levels"] == 3
    assert bool(row["license_matches_original"])


# --------------------------------------------------------------------- discovery
def test_discover_filters_classifies_and_ranks(config: AppConfig, ab_backend: FakeBackend) -> None:
    ab_backend.extra_listing = [
        "random/Qwen3-Uncensored",  # not abliterated -> dropped
        "someone/Qwen3-4B-abliterated",
        "bartowski/Qwen3-4B-abliterated-GGUF",
    ]
    df = ab.discover(ab_backend, config, ["Qwen"], known={"huihui-ai/Tiny-Qwen-abliterated"})
    assert "random/Qwen3-Uncensored" not in set(df["repo_id"])
    assert list(df["trust"])[:2] == ["trusted-abliterator", "trusted-quantizer"]
    assert df.set_index("repo_id").at["huihui-ai/Tiny-Qwen-abliterated", "in_catalog"]
    assert df.set_index("repo_id").at["bartowski/Qwen3-4B-abliterated-GGUF", "kind_guess"] == "gguf"
    assert ab_backend.searches == ["Qwen abliterated"]


def test_verify_repo_flags_changes(ab_backend: FakeBackend, group: ab.ModelGroup) -> None:
    v = group.variants[0]
    ok = ab.verify_repo(ab_backend, v.repo_id, v)
    assert ok["availability"] == "OK" and not ok["changed_since_catalog"] and not ok["size_changed"]
    assert ok["code_files"] == "modeling_custom.py" and ok["license_file"]
    stale = replace(v, revision_checked="e" * 40)
    assert ab.verify_repo(ab_backend, v.repo_id, stale)["changed_since_catalog"]
    assert ab.verify_repo(ab_backend, "gone/repo", retries=0)["availability"] == "UNAVAILABLE"


# --------------------------------------------------------------------- archiving
def test_archive_requires_explicit_approval(
    archiver: ab.AbliteratedArchiver, group: ab.ModelGroup, ab_backend: FakeBackend
) -> None:
    batch = archiver.plan(ab.select([group]))
    assert batch.download_bytes == sum(v.total_bytes for v in group.variants)
    assert "--approve-gb" in batch.describe()
    with pytest.raises(ab.ApprovalRequired):
        archiver.archive(batch, approved_gb=None)
    with pytest.raises(ab.ApprovalRequired):
        archiver.archive(batch, approved_gb=0.0)
    assert ab_backend.downloads == []


def test_full_repo_archive_layout_notice_and_links(
    archiver: ab.AbliteratedArchiver, group: ab.ModelGroup, config: AppConfig, registry: ModelRegistry
) -> None:
    batch = archiver.plan(ab.select([group]))
    calls: list[str] = []
    results = archiver.archive(batch, batch.approval_gb, progress=lambda n, t, r: calls.append(r))
    assert [r.status for r in results] == ["complete", "complete"]
    assert calls[-1] == "done"

    target = config.archive_root / "Abliterated-Models" / "Qwen" / "huihui-ai" / "Tiny-Qwen-abliterated" / ("b" * 12)
    assert results[0].target == str(target)
    for name in (*WEIGHTS_FILES, "SHA256.txt", "MANIFEST.json", "ARCHIVE_INFO.json", "ABLITERATION_NOTICE.md"):
        assert (target / name).is_file(), name
    notice = (target / "ABLITERATION_NOTICE.md").read_text()
    assert "acme/Tiny-Instruct" in notice and "modeling_custom.py" in notice and "never executed" in notice
    gguf_dir = config.archive_root / "Abliterated-Models/Qwen/mradermacher/Tiny-Qwen-abliterated-GGUF" / ("c" * 12)
    assert {p.name for p in gguf_dir.glob("*.gguf")} == {"m.Q4_K_M.gguf", "m.Q8_0.gguf", "m.f16.gguf"}

    links = {link["variant_repo"]: link for link in registry.links()}
    assert links["mradermacher/Tiny-Qwen-abliterated-GGUF"]["original_repo"] == "acme/Tiny-Instruct"
    assert links["huihui-ai/Tiny-Qwen-abliterated"]["role"] == "weights"
    assert set(ab.progress(batch)["state"]) == {"complete"}


def test_rerun_skips_healthy_files_and_needs_no_approval(
    archiver: ab.AbliteratedArchiver, group: ab.ModelGroup, ab_backend: FakeBackend
) -> None:
    first = archiver.plan(ab.select([group]))
    archiver.archive(first, first.approval_gb)
    downloads = len(ab_backend.downloads)
    again = archiver.plan(ab.select([group]))
    assert again.download_bytes == 0
    results = archiver.archive(again, approved_gb=None)
    assert [r.status for r in results] == ["complete", "complete"]
    assert len(ab_backend.downloads) == downloads  # nothing fetched twice


def test_interrupted_batch_continues_and_resumes(
    archiver: ab.AbliteratedArchiver, group: ab.ModelGroup, ab_backend: FakeBackend
) -> None:
    ab_backend.fail_times = 3  # > max_retries (2): the first repo fails, the second succeeds
    batch = archiver.plan(ab.select([group]))
    results = archiver.archive(batch, batch.approval_gb)
    assert [r.status for r in results] == ["failed", "complete"]
    retry = archiver.plan(ab.select([group]))
    assert 0 < retry.download_bytes < batch.download_bytes
    assert [r.status for r in archiver.archive(retry, retry.approval_gb)] == ["complete", "complete"]


def test_storage_guard_blocks_batch(
    config: AppConfig, ab_backend: FakeBackend, registry: ModelRegistry, group: ab.ModelGroup
) -> None:
    tight = replace(config, storage=StorageConfig(reserve_gb=10**9, max_download_gb=1))
    archiver = ab.AbliteratedArchiver(tight, ab_backend, registry)
    batch = archiver.plan(ab.select([group]))
    assert not batch.storage.ok
    with pytest.raises(RuntimeError, match="Storage check failed"):
        archiver.archive(batch, batch.approval_gb)
    assert ab_backend.downloads == []


def test_unavailable_repo_is_skipped(archiver: ab.AbliteratedArchiver, group: ab.ModelGroup) -> None:
    missing = replace(group.variants[0], repo_id="gone/Qwen-abliterated")
    broken = replace(group, variants=[missing, group.variants[1]])
    batch = archiver.plan(ab.select([broken]))
    assert batch.items[0].error and "not found" in batch.items[0].error
    results = archiver.archive(batch, batch.approval_gb)
    assert [r.status for r in results] == ["skipped", "complete"]


def test_pinned_revision_and_latest(archiver: ab.AbliteratedArchiver, group: ab.ModelGroup) -> None:
    v = group.variants[0]
    assert archiver.request(group, v).revision == v.revision_checked
    req = archiver.request(group, v, latest=True)
    assert req.revision is None and req.developer_layout and req.allow_patterns == []


def test_progress_counts_partial_downloads(archiver: ab.AbliteratedArchiver, group: ab.ModelGroup) -> None:
    batch = archiver.plan(ab.select([group], roles=["gguf"]))
    target = batch.items[0].plan.target_dir  # type: ignore[union-attr]
    cache = target / ".cache" / "huggingface" / "download"
    cache.mkdir(parents=True)
    (cache / "abc.incomplete").write_bytes(b"x" * 1000)
    row = ab.progress(batch).iloc[0]
    assert row["state"] == "partial (resumable)" and 0 < row["percent"] < 100


def test_versions_and_report(
    archiver: ab.AbliteratedArchiver, group: ab.ModelGroup, registry: ModelRegistry, config: AppConfig, tmp_path: Path
) -> None:
    batch = archiver.plan(ab.select([group], roles=["weights"]))
    archiver.archive(batch, batch.approval_gb)
    vers = ab.versions(registry, [group])
    assert list(vers["repo_id"]) == ["huihui-ai/Tiny-Qwen-abliterated"] and vers["is_catalog_revision"].all()
    paths = ab.write_report(registry, [group], config, tmp_path / "reports")
    assert all(p.exists() for p in paths.values())
    data = json.loads(paths["json"].read_text())
    status = {r["repo_id"]: r["archive_status"] for r in data["rows"]}
    assert status == {
        "huihui-ai/Tiny-Qwen-abliterated": "complete",
        "mradermacher/Tiny-Qwen-abliterated-GGUF": "not archived",
    }
    assert "Verified complete: 1" in paths["md"].read_text()


# --------------------------------------------------------------------------- CLI
def test_cli_plan_archive_and_report(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    ab_backend: FakeBackend,
    group: ab.ModelGroup,
    capsys: pytest.CaptureFixture[str],
) -> None:
    from dataclasses import asdict

    from ai_archive import cli

    catalog = tmp_path / "ab.yaml"
    catalog.write_text(
        json.dumps(
            {
                "groups": [
                    {
                        "id": group.id,
                        "family": group.family,
                        "params": group.params,
                        "original": asdict(group.original),
                        "variants": [asdict(v) for v in group.variants],
                    }
                ]
            }
        )
    )
    cfg = tmp_path / "config.yaml"
    cfg.write_text(
        json.dumps(
            {
                "archive_root": str(tmp_path / "AI-Archive"),
                "storage": {"reserve_gb": 0, "max_download_gb": 1},
                "download": {"backoff_seconds": 0, "max_retries": 1},
                "abliterated": {"catalog_path": str(catalog)},
            }
        )
    )
    monkeypatch.setattr(cli, "_backend", lambda: ab_backend)
    base = ["--config", str(cfg), "abliterated"]

    assert cli.main([*base, "compare"]) == 0
    assert cli.main([*base, "plan", "--role", "gguf"]) == 0
    assert "--approve-gb" in capsys.readouterr().out
    assert cli.main([*base, "archive"]) == 3  # refused: no approval
    assert ab_backend.downloads == []
    assert cli.main([*base, "archive", "--approve-gb", "1"]) == 0
    assert cli.main([*base, "versions"]) == 0
    assert cli.main([*base, "report"]) == 0
    out = capsys.readouterr().out
    assert "complete" in out and "abliterated_archive_report.xlsx" in out
