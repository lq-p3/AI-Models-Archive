"""The dashboard's Abliterated Models section, driven headlessly with Streamlit's AppTest."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from tests.conftest import FakeBackend, FakeRepo

pytest.importorskip("streamlit.testing.v1")
from streamlit.testing.v1 import AppTest  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]


def _setup(tmp_path: Path) -> tuple[Path, FakeBackend]:
    weights = FakeRepo(
        "huihui-ai/Tiny-Gemma-abliterated",
        "b" * 40,
        {"README.md": b"# card", "LICENSE": b"Gemma", "model.safetensors": b"W" * 4000},
    )
    gguf = FakeRepo(
        "mlabonne/Tiny-Gemma-abliterated-GGUF", "c" * 40, {"README.md": b"# q", "t.Q4_K_M.gguf": b"G" * 900}
    )

    def variant(repo: FakeRepo, role: str) -> dict[str, object]:
        return {
            "repo_id": repo.repo_id,
            "role": role,
            "developer": repo.repo_id.split("/")[0],
            "files": {k: len(v) for k, v in repo.content.items()},
            "license": "gemma",
            "revision_checked": repo.sha,
        }

    catalog = tmp_path / "ab.yaml"
    catalog.write_text(
        json.dumps(
            {
                "groups": [
                    {
                        "id": "tiny-gemma",
                        "family": "Gemma",
                        "params": "0.1B",
                        "original": {
                            "repo_id": "google/tiny",
                            "developer": "Google",
                            "license": "gemma",
                            "gated": "manual",
                        },
                        "variants": [variant(weights, "weights"), variant(gguf, "gguf")],
                    }
                ]
            }
        )
    )
    config = tmp_path / "config.yaml"
    config.write_text(
        json.dumps(
            {
                "archive_root": str(tmp_path / "AI-Archive"),
                "catalog_path": str(ROOT / "data" / "model_catalog.yaml"),
                "storage": {"reserve_gb": 0, "max_download_gb": 1},
                "download": {"backoff_seconds": 0, "max_retries": 1},
                "abliterated": {"catalog_path": str(catalog)},
            }
        )
    )
    return config, FakeBackend(weights, gguf)


def test_plan_approve_archive_from_dashboard(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import ai_archive.hub_client as hub

    config, backend = _setup(tmp_path)
    monkeypatch.setenv("AIA_CONFIG", str(config))
    monkeypatch.delenv("AIA_ARCHIVE_ROOT", raising=False)
    monkeypatch.setattr(hub, "HfHubBackend", lambda token=None: backend)

    at = AppTest.from_file(str(ROOT / "dashboard.py"), default_timeout=60)
    at.run()
    at.sidebar.radio[0].set_value("English").run()
    assert not at.exception
    metrics = {m.label: m.value for m in at.metric}
    assert metrics["Catalog repositories"] == "2" and metrics["Archived and verified"] == "0/2"

    at.multiselect(key="ab_groups").set_value(["tiny-gemma"]).run()
    next(b for b in at.button if b.label.startswith("Calculate download list")).click().run()
    assert not at.exception and backend.downloads == []

    # Without the approval figure nothing is downloaded.
    at.checkbox(key="ab_confirm").check().run()
    next(b for b in at.button if b.label == "Download full repositories").click().run()
    assert backend.downloads == [] and any("approve" in e.value for e in at.error)

    at.number_input(key="ab_approve").set_value(0.01).run()
    next(b for b in at.button if b.label == "Download full repositories").click().run()
    assert not at.exception and len(backend.downloads) == 2
    target = tmp_path / "AI-Archive/Abliterated-Models/Gemma/huihui-ai/Tiny-Gemma-abliterated" / ("b" * 12)
    assert (target / "ABLITERATION_NOTICE.md").is_file() and (target / "SHA256.txt").is_file()
    assert any("100.0%" in str(p.proto.text) for p in at.get("progress"))
