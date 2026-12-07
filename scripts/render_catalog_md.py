"""Render data/model_catalog.yaml to docs/MODEL_CATALOG.md.

Usage: python scripts/render_catalog_md.py
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ai_archive.model_discovery import PRIORITIES, load_catalog  # noqa: E402


def cell(value: object) -> str:
    return str(value if value not in (None, "") else "—").replace("|", "\\|")


def main() -> None:
    entries = load_catalog(ROOT / "data" / "model_catalog.yaml")
    order = {p: i for i, p in enumerate(PRIORITIES)}
    entries.sort(key=lambda e: (order[e.priority], e.category, e.repo_id))
    total = sum(e.est_selected_gb or 0 for e in entries if e.status != "archived")
    out = [
        "# Model catalog",
        "",
        "Generated from `data/model_catalog.yaml`. Every repository was verified against the official",
        "Hugging Face API in December 2026 (commit recorded per model). Downloads/likes are snapshots.",
        "Sizes are approximate for the recommended file selection; `plan` computes exact sizes.",
        "",
        f"**{len(entries)} models** · approx. **{total:.1f} GB** to download for everything not yet archived.",
        "",
        "| Priority | Model | Category | Params | License | Gated | Selection | ≈GB | Mac M2 8GB | Why | Risks |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for e in entries:
        sel = ", ".join(f"`{p}`" for p in e.allow_patterns) or "whole repo"
        out.append(
            f"| {e.priority} | [{e.repo_id}]({e.url}) | {e.category} | {cell(e.params)} | {cell(e.license)} | "
            f"{cell(e.gated or 'no')} | {sel} | {cell(e.est_selected_gb)} | {cell(e.mac_m2_8gb)} | "
            f"{cell(e.reason)} | {cell(e.risks)} |"
        )
    (ROOT / "docs" / "MODEL_CATALOG.md").write_text("\n".join(out) + "\n", encoding="utf-8")
    print("Wrote docs/MODEL_CATALOG.md")


if __name__ == "__main__":
    main()
