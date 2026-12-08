"""Render data/abliterated_catalog.yaml to docs/ABLITERATED_CATALOG.md.

Usage: python scripts/render_abliterated_md.py
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ai_archive import abliterated as ab  # noqa: E402
from ai_archive.config import load_config  # noqa: E402


def cell(value: object) -> str:
    return str(value if value not in (None, "", []) else "—").replace("|", "\\|")


def main() -> None:
    cfg = load_config(ROOT / "config.yaml")
    groups = ab.load_abliterated_catalog(cfg.abliterated.catalog_path, cfg.abliterated.families)
    df = ab.catalog_dataframe(groups, cfg)
    total = float(df["size_gb"].sum())
    out = [
        "# Abliterated models catalog",
        "",
        "Generated from `data/abliterated_catalog.yaml` by `scripts/render_abliterated_md.py`.",
        "Every repository was read from the official Hugging Face API on 2026-12-08: commit SHA,",
        "license, gated flag, declared base model and the exact size of every file.",
        "Risks and license duties: [ABLITERATED_MODELS.md](ABLITERATED_MODELS.md).",
        "",
        f"**{len(groups)} model groups · {len(df)} repositories · {total:.1f} GB** for the complete repositories.",
        "",
        "## Original vs. abliterated",
        "",
        "| Family | Params | Original | Original license | Original gated | Weights repo | Weights GB "
        "| GGUF repo | GGUF GB | GGUF levels |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for r in ab.comparison_dataframe(groups).itertuples():
        out.append(
            f"| {r.family} | {r.params} | [{r.original}](https://huggingface.co/{r.original}) | {r.original_license} "
            f"| {cell(r.original_gated or 'no')} "
            f"| [{r.abliterated_weights}](https://huggingface.co/{r.abliterated_weights}) "
            f"| {r.weights_size_gb} | [{r.gguf_repo}](https://huggingface.co/{r.gguf_repo}) | {r.gguf_size_gb} "
            f"| {r.gguf_levels} |"
        )
    out += [
        "",
        "## Repositories",
        "",
        "| Repository | Role | Publisher trust | License | LICENSE file | Files | GB | Quantization levels "
        "| Repo code (never executed) | Verified commit |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for r in df.itertuples():
        out.append(
            f"| [{r.repo_id}]({r.url}) | {r.role} | {r.trust} | {r.license} | {'yes' if r.license_file else 'no'} "
            f"| {r.files} | {r.size_gb} | {cell(r.quant_levels)} | {cell(r.code_files)} | `{r.revision_checked[:12]}` |"
        )
    notes = [(v.repo_id, v.notes) for g in groups for v in g.variants if v.notes]
    if notes:
        out += ["", "## Notes", ""] + [f"* **{repo}** — {note}" for repo, note in notes]
    (ROOT / "docs" / "ABLITERATED_CATALOG.md").write_text("\n".join(out) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
