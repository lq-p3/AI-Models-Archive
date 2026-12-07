"""Generate notebooks/AI_Models_Archive.ipynb (keeps the notebook diff-friendly in git).

Usage: python scripts/build_notebook.py
"""

from __future__ import annotations

import json
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "notebooks" / "AI_Models_Archive.ipynb"

CELLS: list[tuple[str, str]] = [
    (
        "md",
        """# 🗄️ AI Models Archive — Google Colab

**المالك:** Ali Abdullah Alqahtani · [GitHub](https://github.com/lq-p3)

هذا الـ Notebook يشغّل النظام على Colab ويخزن كل شيء في Google Drive.
كل خلية تشرح **ماذا تفعل، ولماذا، وما المدخلات والمخرجات**.

| المرحلة | الخلية |
|---|---|
| Phase 1 | فحص الأرشيف الحالي |
| Phase 2 | إنشاء هيكلة المجلدات |
| Phase 3 | جدول تقييم النماذج |
| Phase 4–5 | خطة التحميل ← التحميل ← التحقق |
| Phase 6 | السجل المركزي SQLite + التصدير |
| Phase 7 | لوحة التحكم |
| Phase 9 | فحص التحديثات |

> ⚠️ لا تحذف هذه الخلايا أي ملف. التحميلات الكبيرة تحتاج تأكيدًا صريحًا منك (`CONFIRM = True`).""",
    ),
    (
        "md",
        """## 1) ربط Google Drive

`drive.mount` يجعل Drive يظهر كمجلد عادي في `/content/drive/MyDrive`.
أي ملف يُكتب هناك يبقى بعد انتهاء جلسة Colab (بخلاف `/content` الذي يُمسح).""",
    ),
    (
        "code",
        """from google.colab import drive
drive.mount('/content/drive')""",
    ),
    (
        "md",
        """## 2) الحصول على كود المشروع

**الخيار A (موصى به):** انسخ مجلد المشروع إلى `MyDrive/AI-Archive/Scripts/AI-Models-Archive` مرة واحدة.

**الخيار B:** استنساخ المستودع الخاص من GitHub. أضف Secret في Colab (أيقونة 🔑) باسم `GH_TOKEN`
يحمل *Fine-grained token* بصلاحية قراءة فقط لهذا المستودع. لا تكتب التوكن داخل الكود أبدًا.""",
    ),
    (
        "code",
        """import os, subprocess, pathlib

PROJECT = pathlib.Path('/content/drive/MyDrive/AI-Archive/Scripts/AI-Models-Archive')

if not PROJECT.exists():
    from google.colab import userdata
    token = userdata.get('GH_TOKEN')  # read from Colab Secrets, never printed
    PROJECT = pathlib.Path('/content/AI-Models-Archive')
    subprocess.run(['git', 'clone', '--depth', '1',
                    f'https://x-access-token:{token}@github.com/lq-p3/AI-Models-Archive.git', str(PROJECT)],
                   check=True, capture_output=True)
    del token

os.chdir(PROJECT)
print('Project:', PROJECT)""",
    ),
    (
        "md",
        """## 3) تثبيت المكتبات

| المكتبة | لماذا |
|---|---|
| `huggingface_hub` | المكتبة الرسمية: قراءة بيانات المستودعات وتحميل الملفات مع الاستكمال |
| `pandas` + `openpyxl` | الجداول والتصدير إلى CSV / Excel |
| `PyYAML` | قراءة `config.yaml` و `model_catalog.yaml` |
| `streamlit` + `plotly` | لوحة التحكم والرسوم |""",
    ),
    (
        "code",
        """!pip install -q -r requirements.txt
import huggingface_hub; print('huggingface_hub', huggingface_hub.__version__)""",
    ),
    (
        "md",
        """## 4) الإعدادات وتسجيل الأحداث

* `load_config` يقرأ `config.yaml` (مسار الأرشيف، الحد الأقصى للتحميل، المساحة الاحتياطية).
* `setup_logging` يكتب كل عملية إلى `AI-Archive/Logs/archive.jsonl` بصيغة JSON Lines.
* `HF_TOKEN` اختياري — النماذج العامة لا تحتاجه. ستحتاجه فقط للنماذج المقيدة (Gated) مثل Llama وGemma
  بعد إنشاء حساب وقبول ترخيصها. ضعه في Colab Secrets باسم `HF_TOKEN`.""",
    ),
    (
        "code",
        """from ai_archive.config import load_config
from ai_archive.logging_setup import setup_logging
from ai_archive.hub_client import HfHubBackend
from ai_archive.model_registry import ModelRegistry
from ai_archive.archive_manager import ArchiveManager, ArchiveRequest
from ai_archive.storage_manager import StorageManager, human_size

try:
    from google.colab import userdata
    os.environ.setdefault('HF_TOKEN', userdata.get('HF_TOKEN') or '')
except Exception:
    pass  # no secret configured: public repos only

cfg = load_config('config.yaml')
setup_logging(cfg.logs_dir)
backend = HfHubBackend(token=os.environ.get('HF_TOKEN') or None)
registry = ModelRegistry(cfg.registry_path)
manager = ArchiveManager(cfg, backend, registry)
storage = StorageManager(cfg)
print(cfg.archive_root)
print('limit per run:', cfg.storage.max_download_gb, 'GB | reserve:', cfg.storage.reserve_gb, 'GB')""",
    ),
    (
        "md",
        """## Phase 1 — فحص الأرشيف الحالي

نقارن الملفات الموجودة في Drive بقائمة الملفات الرسمية في Hugging Face **عند commit محدد**:
الاسم والحجم بالبايت. هذا فحص سريع (لا يقرأ محتوى الملفات).""",
    ),
    (
        "code",
        """import pandas as pd
EXISTING = cfg.archive_root / 'Qwen2.5-1.5B-GGUF'
snap = backend.snapshot('Qwen/Qwen2.5-1.5B-Instruct-GGUF', revision='91cad51170dc346986eccefdc2dd33a9da36ead9')

rows = []
for f in snap.files:
    p = EXISTING / f.path
    local = p.stat().st_size if p.exists() else None
    rows.append({'file': f.path, 'hub_bytes': f.size, 'drive_bytes': local,
                 'match': local == f.size, 'official_sha256': (f.sha256 or '')[:16]})
df = pd.DataFrame(rows)
display(df)
print('All files present with exact size:', bool(df['match'].all()))
print('Disk:', storage.status())""",
    ),
    (
        "md",
        """## Phase 2 — إنشاء هيكلة المجلدات

`ensure_structure` ينشئ المجلدات الناقصة فقط ولا يلمس الموجود. الهيكلة لكل نموذج:

```
AI-Archive/<Category>/<Family>/<owner__repo>/<commit[:12]>/
```
كل إصدار جديد له مجلد مستقل، لذلك التحديث لا يستبدل النسخة القديمة أبدًا.""",
    ),
    (
        "code",
        """created = storage.ensure_structure()
print('Created:', [p.name for p in created] or 'nothing (already exists)')""",
    ),
    (
        "md",
        """## Phase 3 — جدول تقييم النماذج

القائمة في `data/model_catalog.yaml`: كل مستودع فيها تم التحقق من وجوده عبر Hugging Face API،
ومعه الترخيص والـ commit وعدد التحميلات. `refresh` يعيد قراءة البيانات **الآن** ويحسب الحجم الدقيق
للملفات المختارة قبل أي تحميل.""",
    ),
    (
        "code",
        """from ai_archive.model_discovery import load_catalog, evaluation_table, refresh, write_evaluation_report
entries = load_catalog(cfg.catalog_path)
write_evaluation_report(entries, cfg.reports_dir)
display(evaluation_table(entries))""",
    ),
    (
        "code",
        """# Live check: availability, renames, license changes, exact selected size, Mac fit
live = refresh(entries, backend, cfg)
live.to_csv(cfg.reports_dir / 'model_live_refresh.csv', index=False)
display(live)
print('Total selected (GB):', round(live['selected_gb'].fillna(0).sum(), 2))""",
    ),
    (
        "md",
        """## Phase 4–5 — تسجيل النموذج الموجود (Adopt) والتحقق منه

`adopt` لا يحرّك المجلد ولا يعيد التحميل. يحسب SHA256 لكل ملف ويقارنه بالبصمة الرسمية،
ثم يكتب `ARCHIVE_INFO.json`, `SHA256.txt`, `MANIFEST.json`, `MODEL_INFO.md`, `REQUIREMENTS.txt`.

⏱️ قراءة 13.3 GB من Drive تستغرق عدة دقائق.""",
    ),
    (
        "code",
        """result = manager.adopt(
    ArchiveRequest('Qwen/Qwen2.5-1.5B-Instruct-GGUF', 'Original-Models', 'Qwen',
                   revision='91cad51170dc346986eccefdc2dd33a9da36ead9', priority='Critical'),
    EXISTING,
)
print(result.status)
display(pd.DataFrame([c.to_dict() for c in result.checks])[['path', 'status', 'size', 'detail']])""",
    ),
    (
        "md",
        """## خطة التحميل (Dry run) — لا يتم تحميل أي شيء

`plan` يعرض: الـ commit المثبت، الملفات المختارة، الموجود مسبقًا، الحجم المطلوب، المساحة بعد التحميل،
وقرار OK/BLOCKED حسب `max_download_gb` و `reserve_gb`، والتحذيرات (كود Python، Gated، ترخيص مفقود).""",
    ),
    (
        "code",
        """by_id = {e.repo_id: e for e in entries}
REPO = 'Qwen/Qwen3-4B-GGUF'   # change me
e = by_id[REPO]
request = ArchiveRequest(REPO, e.category, e.family, allow_patterns=e.allow_patterns, priority=e.priority)
plan = manager.plan(request)
print(plan.describe())""",
    ),
    (
        "md",
        """## التحميل الفعلي

* التحميل مثبت على commit SHA.
* `huggingface_hub` يستكمل الملفات الناقصة ويتخطى المكتملة، ويعرض الحجم والسرعة.
* أخطاء الشبكة و 429 و 5xx يُعاد تنفيذها تلقائيًا مع Exponential backoff.
* لا يتم تشغيل أي كود من المستودع، ولا يُستخدم `trust_remote_code`.

غيّر `CONFIRM = True` بعد مراجعة الخطة.""",
    ),
    (
        "code",
        """CONFIRM = False
if CONFIRM:
    result = manager.archive(request)
    print(result.status, result.plan.target_dir)
else:
    print('Review the plan above, then set CONFIRM = True')""",
    ),
    (
        "md",
        """## التحقق الدوري والملفات المكررة

`verify` يعيد حساب SHA256 لكل النماذج المسجلة دون إنترنت (من `MANIFEST.json`).
`find_duplicates` يقارن الأحجام أولًا ثم يحسب البصمة فقط للملفات المتساوية — ولا يحذف شيئًا.""",
    ),
    (
        "code",
        """from ai_archive.integrity_checker import find_duplicates, local_files, summarize
for rec in registry.search():
    if rec.status in ('complete', 'corrupted'):
        print(rec.repo_id, summarize(manager.reverify(rec.id)))

dups = find_duplicates(local_files(cfg.archive_root))
print('Duplicate groups:', len(dups))""",
    ),
    ("md", """## Phase 6 — السجل المركزي والتصدير"""),
    (
        "code",
        """paths = registry.export(cfg.archive_root / 'Model-Registry')
print(paths)
display(registry.dataframe())""",
    ),
    (
        "md",
        """## Phase 9 — فحص التحديثات

يقارن الـ commit المؤرشف بالحالي في Hub، ويكشف: تحديث متاح، مستودع محذوف/مقيد، تغيير اسم، تغيير ترخيص.
التقرير يُحفظ في `Reports/update_report_<date>.md`. لا يتم تحميل أي تحديث تلقائيًا.""",
    ),
    (
        "code",
        """from ai_archive.update_checker import check_updates, write_report
findings = check_updates(registry, backend)
print(write_report(findings, cfg.reports_dir))
display(pd.DataFrame([f.__dict__ for f in findings]))""",
    ),
    ("md", """## Phase 7 — لوحة التحكم داخل Colab"""),
    (
        "code",
        """import subprocess, time
subprocess.Popen(['streamlit', 'run', 'dashboard.py', '--server.port', '8501', '--server.headless', 'true'],
                 env={**os.environ, 'AIA_ARCHIVE_ROOT': str(cfg.archive_root)})
time.sleep(6)
from google.colab import output
output.serve_kernel_port_as_window(8501)""",
    ),
    (
        "md",
        """## أخطاء شائعة وحلولها

| الخطأ | السبب | الحل |
|---|---|---|
| `GatedRepoAccessError` | مستودع مقيد (Llama, Gemma) | أنشئ حساب HF، اقبل الترخيص، أضف `HF_TOKEN` |
| `RepoUnavailableError` | المستودع حُذف أو تغير اسمه | راجع `refresh`؛ النسخة المؤرشفة تبقى صالحة |
| `Storage check failed` | تجاوز الحد أو المساحة | قلل الملفات عبر `allow_patterns` أو ارفع `max_download_gb` |
| HTTP 429 | تجاوز حد الطلبات | النظام يعيد المحاولة تلقائيًا؛ الحساب يرفع الحد |
| انقطاع Colab أثناء التحميل | انتهاء الجلسة | أعد تشغيل نفس الخلية: الملفات المكتملة تُتخطى والجزئية تُستكمل |
| `corrupted` | حجم/بصمة لا تطابق | أعد `archive` لنفس الطلب؛ الملف التالف يُستبدل بالتحميل |""",
    ),
]


def to_lines(src: str) -> list[str]:
    lines = src.split("\n")
    return [line + "\n" for line in lines[:-1]] + [lines[-1]]


def main() -> None:
    cells = []
    for kind, src in CELLS:
        cell = {"cell_type": "markdown" if kind == "md" else "code", "metadata": {}, "source": to_lines(src)}
        if kind == "code":
            cell.update(execution_count=None, outputs=[])
        cells.append(cell)
    nb = {
        "cells": cells,
        "metadata": {
            "colab": {"provenance": [], "toc_visible": True},
            "kernelspec": {"display_name": "Python 3", "name": "python3"},
            "language_info": {"name": "python"},
        },
        "nbformat": 4,
        "nbformat_minor": 0,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(nb, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"Wrote {OUT}")


if __name__ == "__main__":
    main()
