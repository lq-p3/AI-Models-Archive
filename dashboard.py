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
from ai_archive import abliterated as ab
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
        "ab": "Abliterated Models",
        "ab_warn": "Abliterated models have their refusal behaviour removed. Research and evaluation use only; "
        "the original licenses still apply. See docs/ABLITERATED_MODELS.md.",
        "ab_repos": "Catalog repositories",
        "ab_size": "Full catalog size",
        "ab_done": "Archived and verified",
        "ab_disk": "On disk",
        "ab_available": "Available models",
        "ab_compare": "Original vs. abliterated",
        "ab_licenses": "Licenses",
        "ab_versions": "Archived versions",
        "ab_no_versions": "No revision archived yet.",
        "ab_archive": "Archive full repositories",
        "ab_groups": "Model groups",
        "ab_roles": "Repositories",
        "ab_latest": "Use current main instead of the verified commit",
        "ab_plan": "Calculate download list (reads the Hub, downloads nothing)",
        "ab_approve": "Approve download size (GB) — type the figure shown in the plan",
        "ab_confirm": "I reviewed the list, sizes and licenses",
        "ab_run": "Download full repositories",
        "ab_progress": "Download progress (read from disk — also shows interrupted downloads)",
        "ab_refresh": "Refresh progress",
        "ab_resume": "An interrupted download resumes from where it stopped: plan again and run the same batch.",
        "ab_verify": "Verify file integrity (SHA256)",
        "ab_hub": "Search Hugging Face for new abliterated repos",
        "ab_query": "Extra search words (optional)",
        "ab_search_btn": "Search the Hub",
        "ab_candidates": "Candidates are not archived until verified and added to data/abliterated_catalog.yaml.",
        "ab_report": "Export archiving report",
        "families": "Families",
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
        "ab": "Abliterated Models",
        "ab_warn": "نماذج Abliterated أُزيل منها سلوك الرفض. للبحث والتقييم فقط، وتراخيص النماذج الأصلية تبقى سارية. "
        "راجع docs/ABLITERATED_MODELS.md.",
        "ab_repos": "مستودعات القائمة",
        "ab_size": "الحجم الكامل للقائمة",
        "ab_done": "مؤرشفة وتم التحقق منها",
        "ab_disk": "المحفوظ على Drive",
        "ab_available": "النماذج المتاحة",
        "ab_compare": "مقارنة الأصلي بالمعدّل",
        "ab_licenses": "التراخيص",
        "ab_versions": "الإصدارات المؤرشفة",
        "ab_no_versions": "لم تتم أرشفة أي إصدار بعد.",
        "ab_archive": "أرشفة المستودعات كاملة",
        "ab_groups": "مجموعات النماذج",
        "ab_roles": "المستودعات",
        "ab_latest": "استخدم آخر نسخة main بدل الـ commit الموثّق",
        "ab_plan": "احسب قائمة التحميل (يقرأ من Hub ولا يحمّل شيئًا)",
        "ab_approve": "اعتماد حجم التحميل (GB) — اكتب الرقم الظاهر في الخطة",
        "ab_confirm": "راجعت القائمة والأحجام والتراخيص",
        "ab_run": "تحميل المستودعات كاملة",
        "ab_progress": "تقدّم التحميل (يُقرأ من القرص ويُظهر التحميلات المنقطعة)",
        "ab_refresh": "تحديث التقدّم",
        "ab_resume": "التحميل المنقطع يُستكمل من حيث توقف: احسب الخطة مجددًا وشغّل الدفعة نفسها.",
        "ab_verify": "التحقق من سلامة الملفات (SHA256)",
        "ab_hub": "البحث في Hugging Face عن مستودعات Abliterated جديدة",
        "ab_query": "كلمات بحث إضافية (اختياري)",
        "ab_search_btn": "ابحث في Hub",
        "ab_candidates": "النتائج مرشّحة فقط، ولا تُؤرشف قبل التحقق منها وإضافتها إلى data/abliterated_catalog.yaml.",
        "ab_report": "تصدير تقرير الأرشفة",
        "families": "العائلات",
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
    tabs = st.tabs(
        [t["overview"], t["models"], t["catalog"], t["ab"], t["add"], t["integrity"], t["logs"], t["reports"]]
    )

    with tabs[0]:
        overview(cfg, registry, df, t)
    with tabs[1]:
        models_tab(registry, df, t, cfg)
    with tabs[2]:
        st.subheader(t["eval"])
        st.dataframe(evaluation_table(load_catalog(cfg.catalog_path)), use_container_width=True, hide_index=True)
    with tabs[3]:
        abliterated_tab(cfg, registry, t)
    with tabs[4]:
        add_tab(cfg, registry, t)
    with tabs[5]:
        integrity_tab(cfg, registry, df, t)
    with tabs[6]:
        logs_tab(cfg, registry, t)
    with tabs[7]:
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


def _hub_backend():  # type: ignore[no-untyped-def]
    from ai_archive.hub_client import HfHubBackend

    return HfHubBackend(token=os.environ.get("HF_TOKEN") or None)


def abliterated_tab(cfg: AppConfig, registry: ModelRegistry, t: dict[str, str]) -> None:
    """Discovery, comparison, approval-gated full-repo archiving, progress, integrity, versions, reports."""
    st.warning(t["ab_warn"])
    groups = ab.load_abliterated_catalog(cfg.abliterated.catalog_path, cfg.abliterated.families)
    status = ab.status_dataframe(registry, groups, cfg)
    disk = StorageManager(cfg).status()

    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric(t["ab_repos"], len(status))
    c2.metric(t["ab_size"], f"{status['size_gb'].sum():.1f} GB")
    c3.metric(t["ab_done"], f"{int((status['archive_status'] == 'complete').sum())}/{len(status)}")
    c4.metric(t["ab_disk"], f"{status['on_disk_gb'].sum():.2f} GB")
    c5.metric(t["free"], human_size(disk.free_bytes) if disk.reliable else "—", help=f"{t['free_src']}: {disk.source}")

    # ---- search + available models
    st.subheader(t["ab_available"])
    s1, s2, s3 = st.columns([3, 3, 2])
    text = s1.text_input(t["search"], key="ab_search")
    fams = s2.multiselect(t["families"], list(cfg.abliterated.families), key="ab_fams")
    roles = s3.multiselect(t["ab_roles"], list(ab.ROLES), default=list(ab.ROLES), key="ab_roles")
    view = status
    if text:
        mask = view["repo_id"].str.contains(text, case=False) | view["original"].str.contains(text, case=False)
        view = view[mask]
    if fams:
        view = view[view["family"].isin(fams)]
    if roles:
        view = view[view["role"].isin(roles)]
    cols = [
        "family",
        "repo_id",
        "role",
        "trust",
        "size_gb",
        "files",
        "quant_levels",
        "archive_status",
        "archived_revision",
        "on_disk_gb",
    ]
    st.dataframe(
        view[cols],
        use_container_width=True,
        hide_index=True,
        column_config={"repo_id": st.column_config.TextColumn(width="large")},
    )
    st.plotly_chart(
        px.bar(
            view,
            x="size_gb",
            y="repo_id",
            color="role",
            orientation="h",
            template="plotly_dark",
            title=t["ab_size"],
            labels={"size_gb": "GB", "repo_id": ""},
        ),
        use_container_width=True,
    )

    with st.expander(t["ab_compare"], expanded=False):
        st.dataframe(ab.comparison_dataframe(groups), use_container_width=True, hide_index=True)
    with st.expander(t["ab_licenses"], expanded=False):
        lic = status[["repo_id", "license", "license_file", "gated", "original"]].merge(
            ab.comparison_dataframe(groups)[["original", "original_license", "original_gated"]], on="original"
        )
        st.dataframe(lic, use_container_width=True, hide_index=True)
    with st.expander(t["ab_versions"], expanded=False):
        vers = ab.versions(registry, groups)
        if vers.empty:
            st.info(t["ab_no_versions"])
        else:
            st.dataframe(vers, use_container_width=True, hide_index=True)

    # ---- archive
    st.subheader(t["ab_archive"])
    a1, a2 = st.columns([3, 2])
    chosen = a1.multiselect(t["ab_groups"], [g.id for g in groups], key="ab_groups")
    chosen_roles = a2.multiselect(t["ab_roles"], list(ab.ROLES), default=list(ab.ROLES), key="ab_plan_roles")
    latest = st.checkbox(t["ab_latest"], key="ab_latest")
    archiver = None
    if st.button(t["ab_plan"], disabled=not chosen):
        archiver = ab.AbliteratedArchiver(cfg, _hub_backend(), registry)
        with st.spinner("Hugging Face API ..."):
            st.session_state["ab_batch"] = archiver.plan(ab.select(groups, chosen, chosen_roles), latest=latest)
    batch = st.session_state.get("ab_batch")
    if batch is not None:
        st.dataframe(batch.table(), use_container_width=True, hide_index=True)
        st.code(batch.describe())
        approved = st.number_input(t["ab_approve"], min_value=0.0, step=0.01, format="%.2f", key="ab_approve")
        ok = st.checkbox(t["ab_confirm"], key="ab_confirm")
        if st.button(t["ab_run"], type="primary", disabled=not ok):
            archiver = archiver or ab.AbliteratedArchiver(cfg, _hub_backend(), registry)
            bar = st.progress(0.0)
            try:
                results = archiver.archive(
                    batch, approved, progress=lambda n, total, repo: bar.progress(min(n / total, 1.0), text=repo)
                )
            except (ab.ApprovalRequired, RuntimeError) as exc:
                st.error(str(exc))
            else:
                st.dataframe(pd.DataFrame([r.__dict__ for r in results]), use_container_width=True, hide_index=True)
        st.markdown(f"**{t['ab_progress']}**")
        st.caption(t["ab_resume"])
        st.button(t["ab_refresh"])  # a click re-runs the script, which re-reads the disk
        for row in ab.progress(batch).itertuples():
            st.progress(
                min(row.percent / 100, 1.0),
                text=f"{row.repo_id} · {row.percent}% · {human_size(row.on_disk)} · {row.state}",
            )

    # ---- integrity
    st.subheader(t["ab_verify"])
    archived = [(r.id, r.repo_id, r.revision) for repo in status["repo_id"] for r in registry.find(repo)]
    if archived:
        pick = st.selectbox("Model", archived, format_func=lambda x: f"{x[1]} @ {x[2][:12]}", key="ab_verify_pick")
        if st.button(t["reverify"], key="ab_reverify"):
            with st.spinner("SHA256 ..."):
                checks = ArchiveManager(cfg, _hub_backend(), registry).reverify(int(pick[0]))
            st.dataframe(pd.DataFrame([c.to_dict() for c in checks]), use_container_width=True, hide_index=True)
    else:
        st.info(t["ab_no_versions"])

    # ---- hub discovery
    with st.expander(t["ab_hub"], expanded=False):
        q1, q2 = st.columns([3, 2])
        query = q1.text_input(t["ab_query"], key="ab_query")
        hub_fams = q2.multiselect(t["families"], list(cfg.abliterated.families), key="ab_hub_fams")
        if st.button(t["ab_search_btn"]):
            known = {v.repo_id for g in groups for v in g.variants}
            with st.spinner("Hugging Face API ..."):
                found = ab.discover(_hub_backend(), cfg, hub_fams or None, known, query)
            st.caption(t["ab_candidates"])
            st.dataframe(found, use_container_width=True, hide_index=True)

    # ---- report
    if st.button(t["ab_report"]):
        paths = ab.write_report(registry, groups, cfg, cfg.reports_dir)
        for kind, path in paths.items():
            st.download_button(
                f"{t['download']} {kind.upper()}", path.read_bytes(), file_name=path.name, key=f"ab_{kind}"
            )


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
