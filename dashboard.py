"""AI Models Archive — Streamlit dashboard (Arabic / English, dark theme).

Run:  streamlit run dashboard.py
Env:  AIA_ARCHIVE_ROOT=/path/to/AI-Archive  AIA_CONFIG=config.yaml
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

from ai_archive import __version__
from ai_archive.archive_manager import ArchiveManager, ArchiveRequest
from ai_archive.config import AppConfig, load_config
from ai_archive.integrity_checker import find_duplicates, local_files, summarize
from ai_archive.logging_setup import read_log_events, setup_logging
from ai_archive.model_discovery import evaluation_table, load_catalog
from ai_archive.model_registry import STATUSES, ModelRegistry
from ai_archive.storage_manager import StorageManager, human_size

TEXT = {
    "en": {
        "title": "AI Models Archive",
        "subtitle": "Personal archive of open-weight AI models",
        "lang": "Language",
        "overview": "Overview",
        "models": "Models",
        "add": "Add model",
        "integrity": "Integrity",
        "logs": "Errors & logs",
        "reports": "Reports",
        "catalog": "Catalog",
        "n_models": "Archived models",
        "used": "Archive size",
        "free": "Free space",
        "free_src": "Reported by the filesystem",
        "healthy": "Verified",
        "planned": "Planned (catalog)",
        "by_cat": "Models by category",
        "by_size": "Largest models",
        "search": "Search",
        "category": "Category",
        "status": "Status",
        "sort": "Sort by",
        "all": "All",
        "details": "Model details",
        "files": "Files",
        "repo": "Repository (owner/name)",
        "family": "Family",
        "include": "Include patterns (one per line, empty = whole repo)",
        "plan": "Plan (no download)",
        "confirm": "I reviewed the plan and want to download",
        "archive": "Download & archive",
        "reverify": "Re-verify selected model",
        "dups": "Scan for duplicate files",
        "no_dups": "No duplicate files found.",
        "events": "Registry events",
        "errors": "Errors and warnings",
        "export": "Export registry",
        "download": "Download",
        "empty": "No models registered yet. Use the notebook or the Add model tab.",
        "eval": "Pre-download evaluation table",
        "nothing_deleted": "Nothing is deleted automatically.",
    },
    "ar": {
        "title": "أرشيف نماذج الذكاء الاصطناعي",
        "subtitle": "مكتبة شخصية لنماذج الذكاء الاصطناعي مفتوحة الأوزان",
        "lang": "اللغة",
        "overview": "نظرة عامة",
        "models": "النماذج",
        "add": "إضافة نموذج",
        "integrity": "سلامة الملفات",
        "logs": "الأخطاء والسجلات",
        "reports": "التقارير",
        "catalog": "القائمة المستهدفة",
        "n_models": "النماذج المؤرشفة",
        "used": "حجم الأرشيف",
        "free": "المساحة المتاحة",
        "free_src": "حسب نظام الملفات",
        "healthy": "تم التحقق منها",
        "planned": "مخطط لها (القائمة)",
        "by_cat": "توزيع النماذج حسب الفئة",
        "by_size": "أكبر النماذج حجمًا",
        "search": "بحث",
        "category": "الفئة",
        "status": "الحالة",
        "sort": "ترتيب حسب",
        "all": "الكل",
        "details": "معلومات النموذج",
        "files": "الملفات",
        "repo": "المستودع (owner/name)",
        "family": "العائلة",
        "include": "أنماط الملفات (نمط في كل سطر، فارغ = المستودع كاملًا)",
        "plan": "خطة التحميل (بدون تحميل)",
        "confirm": "راجعت الخطة وأريد التحميل",
        "archive": "تحميل وأرشفة",
        "reverify": "إعادة التحقق من النموذج المحدد",
        "dups": "البحث عن الملفات المكررة",
        "no_dups": "لا توجد ملفات مكررة.",
        "events": "أحداث السجل",
        "errors": "الأخطاء والتحذيرات",
        "export": "تصدير السجل",
        "download": "تنزيل",
        "empty": "لا توجد نماذج مسجلة بعد. استخدم الـ Notebook أو تبويب إضافة نموذج.",
        "eval": "جدول تقييم النماذج قبل التحميل",
        "nothing_deleted": "لا يتم حذف أي ملف تلقائيًا.",
    },
}

st.set_page_config(page_title="AI Models Archive", page_icon="🗄️", layout="wide")


@st.cache_resource
def get_config() -> AppConfig:
    cfg = load_config(os.environ.get("AIA_CONFIG", "config.yaml"))
    setup_logging(cfg.logs_dir if cfg.archive_root.exists() else None)
    return cfg


def style(rtl: bool) -> None:
    direction = "rtl" if rtl else "ltr"
    st.markdown(
        f"""
        <style>
        .block-container {{ direction: {direction}; padding-top: 2rem; }}
        [data-testid="stSidebar"] {{ direction: {direction}; }}
        [data-testid="stMetric"] {{
            background: rgba(255,255,255,0.03); border: 1px solid rgba(255,255,255,0.08);
            border-radius: 12px; padding: 14px 18px;
        }}
        [data-testid="stMetricValue"] {{ direction: ltr; text-align: {"right" if rtl else "left"}; }}
        .aia-sub {{ opacity: .7; margin-top: -0.8rem; }}
        </style>
        """,
        unsafe_allow_html=True,
    )


def main() -> None:
    cfg = get_config()
    lang = st.sidebar.radio("Language / اللغة", ["العربية", "English"], horizontal=True)
    code = "ar" if lang == "العربية" else "en"
    t = TEXT[code]
    style(code == "ar")

    st.sidebar.markdown(f"**Archive root**  \n`{cfg.archive_root}`")
    st.sidebar.caption(f"v{__version__} · Ali Abdullah Alqahtani")

    st.title(t["title"])
    st.markdown(f"<p class='aia-sub'>{t['subtitle']}</p>", unsafe_allow_html=True)

    registry = ModelRegistry(cfg.registry_path)
    df = registry.dataframe()
    tabs = st.tabs([t["overview"], t["models"], t["catalog"], t["add"], t["integrity"], t["logs"], t["reports"]])

    with tabs[0]:
        overview(cfg, registry, df, t)
    with tabs[1]:
        models_tab(registry, df, t, cfg)
    with tabs[2]:
        st.subheader(t["eval"])
        st.dataframe(evaluation_table(load_catalog(cfg.catalog_path)), use_container_width=True, hide_index=True)
    with tabs[3]:
        add_tab(cfg, registry, t)
    with tabs[4]:
        integrity_tab(cfg, registry, df, t)
    with tabs[5]:
        logs_tab(cfg, registry, t)
    with tabs[6]:
        reports_tab(cfg, registry, t)


def overview(cfg: AppConfig, registry: ModelRegistry, df: pd.DataFrame, t: dict[str, str]) -> None:
    disk = StorageManager(cfg).status()
    archived = df[df["status"] != "planned"] if not df.empty else df
    planned = len(df) - len(archived)
    healthy = int((archived["status"] == "complete").sum()) if not archived.empty else 0
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric(t["n_models"], len(archived))
    c2.metric(t["planned"], planned)
    c3.metric(t["used"], human_size(int(archived["size_bytes"].sum()) if not archived.empty else 0))
    c4.metric(t["free"], human_size(disk.free_bytes) if disk.reliable else "—", help=f"{t['free_src']}: {disk.source}")
    c5.metric(t["healthy"], f"{healthy}/{len(archived)}")
    if df.empty:
        st.info(t["empty"])
        return
    left, right = st.columns(2)
    by_cat = df.groupby(["category", "status"]).size().reset_index(name="models")
    left.plotly_chart(
        px.bar(by_cat, x="category", y="models", color="status", title=t["by_cat"], template="plotly_dark"),
        use_container_width=True,
    )
    top = df[df["size_bytes"] > 0].nlargest(10, "size_bytes").assign(gb=lambda d: d["size_bytes"] / 1024**3)
    right.plotly_chart(
        px.bar(top, x="gb", y="repo_id", orientation="h", title=t["by_size"], template="plotly_dark"),
        use_container_width=True,
    )


def models_tab(registry: ModelRegistry, df: pd.DataFrame, t: dict[str, str], cfg: AppConfig) -> None:
    c1, c2, c3, c4 = st.columns([3, 2, 2, 2])
    text = c1.text_input(t["search"])
    cat = c2.selectbox(t["category"], [t["all"], *cfg.categories])
    status = c3.selectbox(t["status"], [t["all"], *STATUSES])
    sort = c4.selectbox(t["sort"], ["archived_at", "size_bytes", "repo_id", "category", "priority"])
    records = registry.search(
        text=text,
        category=None if cat == t["all"] else cat,
        status=None if status == t["all"] else status,
        sort_by=sort,
    )
    if not records:
        st.info(t["empty"])
        return
    table = pd.DataFrame([r.__dict__ for r in records])
    table["size"] = table["size_bytes"].map(human_size)
    shown = ["id", "repo_id", "category", "family", "revision", "license", "size", "status", "priority", "archived_at"]
    st.dataframe(table[shown], use_container_width=True, hide_index=True)

    st.subheader(t["details"])
    choice = st.selectbox("ID", table["id"].tolist(), format_func=lambda i: table.set_index("id").at[i, "repo_id"])
    record = registry.get(int(choice))
    if record:
        info_path = Path(record.path) / "ARCHIVE_INFO.json"
        details = json.loads(info_path.read_text(encoding="utf-8")) if info_path.exists() else record.__dict__
        st.json(details, expanded=False)
        st.markdown(f"**{t['files']}**")
        st.dataframe(pd.DataFrame(registry.files(record.id or 0)), use_container_width=True, hide_index=True)


def add_tab(cfg: AppConfig, registry: ModelRegistry, t: dict[str, str]) -> None:
    from ai_archive.hub_client import HfHubBackend

    with st.form("add"):
        repo = st.text_input(t["repo"], placeholder="Qwen/Qwen3-4B-GGUF")
        c1, c2 = st.columns(2)
        category = c1.selectbox(t["category"], cfg.categories)
        family = c2.text_input(t["family"], placeholder="Qwen")
        patterns = st.text_area(t["include"], placeholder="*Q4_K_M.gguf")
        planned = st.form_submit_button(t["plan"])
    if not (repo and family):
        return
    request = ArchiveRequest(
        repo, category, family, allow_patterns=[p.strip() for p in patterns.splitlines() if p.strip()]
    )
    manager = ArchiveManager(cfg, HfHubBackend(token=os.environ.get("HF_TOKEN") or None), registry)
    if planned:
        try:
            plan = manager.plan(request)
        except Exception as exc:  # noqa: BLE001 - show any Hub error to the user
            st.error(str(exc))
            return
        st.code(plan.describe())
        st.dataframe(pd.DataFrame([{"file": f.path, "size": human_size(f.size or 0)} for f in plan.selected]))
    if st.checkbox(t["confirm"]) and st.button(t["archive"], type="primary"):
        with st.spinner("..."):
            try:
                result = manager.archive(request)
            except Exception as exc:  # noqa: BLE001
                st.error(str(exc))
                return
        st.success(f"{result.status}: {summarize(result.checks)} → {result.plan.target_dir}")


def integrity_tab(cfg: AppConfig, registry: ModelRegistry, df: pd.DataFrame, t: dict[str, str]) -> None:
    st.caption(t["nothing_deleted"])
    if not df.empty:
        choice = st.selectbox("Model", df["id"].tolist(), format_func=lambda i: df.set_index("id").at[i, "repo_id"])
        if st.button(t["reverify"]):
            from ai_archive.hub_client import HfHubBackend

            with st.spinner("SHA256 ..."):
                checks = ArchiveManager(cfg, HfHubBackend(), registry).reverify(int(choice))
            st.dataframe(pd.DataFrame([c.to_dict() for c in checks]), use_container_width=True, hide_index=True)
    if st.button(t["dups"]):
        dups = find_duplicates(local_files(cfg.archive_root))
        if not dups:
            st.success(t["no_dups"])
        for digest, paths in dups.items():
            st.warning(f"{digest[:16]} · {human_size(paths[0].stat().st_size)}")
            st.code("\n".join(str(p) for p in paths))


def logs_tab(cfg: AppConfig, registry: ModelRegistry, t: dict[str, str]) -> None:
    st.subheader(t["errors"])
    errors = read_log_events(cfg.logs_dir, levels={"ERROR", "WARNING"})
    st.dataframe(pd.DataFrame(errors), use_container_width=True, hide_index=True)
    st.subheader(t["events"])
    st.dataframe(pd.DataFrame(registry.events()), use_container_width=True, hide_index=True)


def reports_tab(cfg: AppConfig, registry: ModelRegistry, t: dict[str, str]) -> None:
    if st.button(t["export"]):
        paths = registry.export(cfg.archive_root / "Model-Registry")
        for kind, path in paths.items():
            st.download_button(f"{t['download']} {kind.upper()}", path.read_bytes(), file_name=path.name, key=kind)
    reports = sorted(cfg.reports_dir.glob("*.md")) if cfg.reports_dir.exists() else []
    for report in reversed(reports[-5:]):
        with st.expander(report.name):
            st.markdown(report.read_text(encoding="utf-8"))


main()
