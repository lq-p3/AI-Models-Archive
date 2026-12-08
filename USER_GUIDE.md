# دليل المستخدم — AI Models Archive

دليل متدرج من المبتدئ إلى المتقدم. الشرح بالعربية والمصطلحات التقنية بالإنجليزية.

---

## المستوى 1 — المفاهيم الأساسية

### ما هو Hugging Face Hub؟
منصة تستضيف النماذج كمستودعات **Git**. كل نموذج = مستودع `owner/name` مثل `Qwen/Qwen3-4B-GGUF`.

| المفهوم | المعنى | لماذا يهمنا |
|---|---|---|
| **Repository** | مجلد Git يحتوي الأوزان والتوثيق | وحدة الأرشفة |
| **Commit SHA** | بصمة من 40 حرفًا لنسخة محددة | نثبت التحميل عليها حتى لا تتغير الملفات |
| **Branch `main`** | مؤشر متحرك لآخر commit | لا نعتمد عليه لأنه يتغير |
| **LFS file** | ملف كبير (gguf/safetensors) مخزن خارج Git | الـ Hub ينشر له `sha256` رسميًا |
| **Model Card** | `README.md` | يحتوي طريقة الاستخدام والقيود والترخيص |
| **Gated repo** | يتطلب حسابًا وقبول ترخيص | لا يمكن تحميله بدون `HF_TOKEN` |

### صيغ الملفات
| الصيغة | الاستخدام | ملاحظات |
|---|---|---|
| `GGUF` | llama.cpp / Ollama / LM Studio | ملف واحد جاهز ومضغوط (Quantized) ومناسب جدًا للماك |
| `safetensors` | Transformers / PyTorch | آمن (لا ينفذ كودًا) وغالبًا بدقة BF16/FP16 |
| `.bin / .pt / .pth` | PyTorch قديم | **Pickle**: قد ينفذ كودًا عند التحميل. انظر SECURITY.md |

### Quantization باختصار
`Q4_K_M` تعني حوالي 4.5 bit لكل وزن. نموذج 4B يصبح حجمه تقريبًا 2.5 GB بدل 8 GB في BF16.
القاعدة العملية لجهاز **M2 بذاكرة 8GB**: نموذج حتى 4B بصيغة Q4/Q5 مريح، ونموذج 7B بصيغة Q4 ممكن بسياق قصير.

---

## المستوى 2 — التشغيل خطوة بخطوة (Colab)

افتح `notebooks/AI_Models_Archive.ipynb` في Colab ونفّذ الخلايا بالترتيب.

### الخطوة 1: ربط Drive
```python
from google.colab import drive

drive.mount("/content/drive")
```
* **المدخل:** لا شيء (ستظهر نافذة إذن).
* **المخرج:** يظهر Drive في المسار `/content/drive/MyDrive`.
* **لماذا:** أي ملف خارج هذا المسار يُحذف عند انتهاء الجلسة.

### الخطوة 2: الإعدادات `load_config`
```python
cfg = load_config("config.yaml")
```
| المعامل في `config.yaml` | المعنى | القيمة الافتراضية |
|---|---|---|
| `archive_root` | جذر الأرشيف | `/content/drive/MyDrive/AI-Archive` |
| `storage.reserve_gb` | مساحة احتياطية تبقى فارغة دائمًا | 10 |
| `storage.max_download_gb` | أقصى حجم لكل عملية تحميل | 20 |
| `download.max_workers` | عدد الملفات التي تُحمَّل بالتوازي | 4 |
| `download.max_retries` | عدد إعادة المحاولات عند فشل الشبكة | 5 |
| `hardware.ram_gb` | ذاكرة جهازك لتقييم التوافق | 8 |

يمكن تجاوز أي مسار بمتغير بيئة مثل `AIA_ARCHIVE_ROOT=/path`.

### الخطوة 3: فحص الأرشيف الحالي (Phase 1)
```python
snap = backend.snapshot("Qwen/Qwen2.5-1.5B-Instruct-GGUF", revision="91cad51...")
```
* `snapshot(repo_id, revision=None)`: يستدعي `HfApi.model_info(files_metadata=True)`.
* **المخرج:** `RepoSnapshot` ويحتوي `sha` (الـ commit)، و`files` (قائمة `RemoteFile(path, size, sha256, blob_id)`)، و`license` و`gated` و`parameters`.
* نقارن `size` لكل ملف بحجمه في Drive. إذا تطابق الكل فالتحميل مكتمل على مستوى الحجم.

### الخطوة 4: إنشاء الهيكلة (Phase 2)
```python
storage.ensure_structure()  # تنشئ المجلدات الناقصة فقط
storage.model_dir("Coding-Models", "Qwen", "Qwen/Qwen2.5-Coder-1.5B-Instruct-GGUF", sha)
# → AI-Archive/Coding-Models/Qwen/Qwen__Qwen2.5-Coder-1.5B-Instruct-GGUF/f86cb2c1fa58
```

### الخطوة 5: تسجيل النموذج الموجود `adopt`
```python
manager.adopt(ArchiveRequest(repo_id, category, family, revision=sha), existing_dir)
```
* لا ينقل المجلد ولا يعيد التحميل.
* يحسب **SHA256** لكل ملف ويقارنه بالبصمة الرسمية.
* يكتب ملفات التوثيق الخمسة ويسجل النموذج في SQLite.

### الخطوة 6: الخطة قبل التحميل `plan`
```python
plan = manager.plan(ArchiveRequest("Qwen/Qwen3-4B-GGUF", "Original-Models", "Qwen", allow_patterns=["*Q4_K_M.gguf"]))
print(plan.describe())
```
| حقل `ArchiveRequest` | المعنى |
|---|---|
| `repo_id` | اسم المستودع |
| `category` | أحد المجلدات العشرة (مثل `Coding-Models`) |
| `family` | عائلة النموذج، تُستخدم في المسار |
| `revision` | commit أو tag؛ الافتراضي هو آخر commit على `main`، ثم يُثبَّت |
| `allow_patterns` | أنماط glob للملفات المطلوبة؛ فارغ = المستودع كاملًا |
| `ignore_patterns` | ملفات تُستبعد دائمًا |
| `dry_run` | `True` = خطة فقط |

ملفات التوثيق (`README.md`, `LICENSE*`, `config.json`, `tokenizer*` …) تُضاف تلقائيًا حتى لو لم تطابق النمط، لأن النموذج بدونها غير قابل للاستخدام وقد يفقد ترخيصه.

**مخرجات `describe()`:** الحجم المطلوب، والمساحة الحالية وبعد التحميل، والمساحة الاحتياطية، والحد، والقرار `OK/BLOCKED`، والتحذيرات.

### الخطوة 7: التحميل `archive`
```python
result = manager.archive(request)  # force=True لتجاوز الحد فقط وليس المساحة
result.status  # 'complete' | 'corrupted'
```
ما يحدث داخليًا:
1. `plan` → تثبيت الـ commit.
2. فحص المساحة. إذا فشل لا يُحمَّل أي بايت.
3. `snapshot_download(repo_id, revision=sha, local_dir=…, allow_patterns=[ملفات محددة])`
   * **Resume:** يكمل الملفات الجزئية.
   * **Skip:** يتخطى الملفات المكتملة.
   * **Progress:** شريط tqdm يعرض الحجم والسرعة.
4. `with_retries`: عند Timeout أو 429 أو 5xx ينتظر 10s ثم 20s ثم 40s…
5. التحقق ثم كتابة التوثيق ثم التسجيل.

### الخطوة 8: التحقق الدوري
```python
manager.reverify(model_id)  # يعمل بدون إنترنت من MANIFEST.json
```
أو من الطرفية داخل مجلد النموذج: `sha256sum -c SHA256.txt` (على الماك: `shasum -a 256 -c SHA256.txt`).

| الحالة | المعنى |
|---|---|
| `ok` | البصمة تطابق الرسمية |
| `unverified` | لا توجد بصمة رسمية (تم حفظ بصمتنا كمرجع) |
| `missing` | الملف غير موجود |
| `size_mismatch` | تحميل جزئي أو تالف |
| `hash_mismatch` | المحتوى مختلف (تلف أو تلاعب) |

---

## المستوى 3 — السجل ولوحة التحكم

### SQLite Registry
```python
registry.search(text="qwen", category="Coding-Models", status="complete", sort_by="size_bytes")
registry.export(out_dir)  # registry.csv / registry.xlsx (models + files) / registry.json
```
`sort_by` يقبل قيمًا محددة فقط (حماية من SQL Injection)، وكل القيم تمر كـ parameters.

### Dashboard
```bash
streamlit run dashboard.py
```
التبويبات: نظرة عامة، النماذج (بحث وفلترة وتفاصيل)، القائمة المستهدفة، **Abliterated Models**، إضافة نموذج (خطة ثم تأكيد ثم تحميل)، سلامة الملفات، الأخطاء والسجلات، التقارير.
اللغة من الشريط الجانبي (العربية مع RTL أو English) والوضع الداكن مفعل في `.streamlit/config.toml`.

---

## المستوى 4 — التحديثات وDocker والتوسعة

### فحص التحديثات
```bash
python -m ai_archive check-updates
```
يكتب `Reports/update_report_<date>.md`. لأرشفة الإصدار الجديد نفّذ `archive` مرة أخرى، فيُحفظ في مجلد commit جديد ويبقى القديم كما هو.
**الجدولة مستقبلًا:** شغّل الأمر عبر `cron` على الماك أو عبر Colab Scheduled notebooks.

### Docker
راجع `docs/DOCKER_RESTORE.md`. نقاط مهمة:
* Colab لا يشغّل Docker daemon، لذلك تُبنى الصور على الماك بـ `scripts/docker_build_and_export.sh`.
* Docker على الماك لا يصل إلى Metal GPU. للسرعة شغّل llama.cpp أو Ollama مباشرة على الجهاز.
* vLLM يحتاج GPU (CUDA) وغير متوافق مع M2.

### Abliterated Models — أرشفة المستودعات كاملة
الدليل الكامل مع المخاطر والتراخيص: [docs/ABLITERATED_MODELS.md](docs/ABLITERATED_MODELS.md).

```python
from ai_archive import abliterated as ab

groups = ab.load_abliterated_catalog(cfg.abliterated.catalog_path)  # 6 مجموعات، 12 مستودعًا موثّقًا
archiver = ab.AbliteratedArchiver(cfg, backend, registry)
batch = archiver.plan(ab.select(groups, ["gemma-3-4b-it"]))  # القائمة + الأحجام + قرار المساحة
print(batch.describe())  # يطبع: Approve with --approve-gb 29.83
results = archiver.archive(batch, approved_gb=29.83)  # بدون الرقم الصحيح: ApprovalRequired
```

| الدالة | المدخلات | المخرجات |
|---|---|---|
| `ab.discover(backend, cfg, families, known, query)` | العائلات وكلمات البحث | جدول مرشحين مع تصنيف الناشر (لا تحميل) |
| `ab.verify_repo(backend, repo_id, expected)` | مستودع وسجله في القائمة | commit الحالي، تغيّر الحجم/الترخيص، التوفر |
| `ab.select(groups, group_ids, roles, families)` | فلاتر | أزواج (مجموعة، مستودع) |
| `archiver.plan(selection, latest=False)` | الاختيار | `BatchPlan`: جدول، حجم كامل، حجم التحميل، رقم الموافقة |
| `archiver.archive(batch, approved_gb, progress)` | الخطة والموافقة | نتيجة لكل مستودع: complete / failed / skipped |
| `ab.progress(batch)` | الخطة | نسبة التقدم من القرص، بما فيها التحميل المنقطع |
| `ab.write_report(registry, groups, cfg, out_dir)` | — | تقرير CSV / Excel / JSON / Markdown |

### إضافة Backend جديد
أي كلاس يطبق `snapshot / download / list_models / search_models` (مثل مرآة داخلية) يمكن تمريره إلى `ArchiveManager` دون تعديل المحرك. هذا تطبيق لمبدأ Dependency Inversion.

---

## الأخطاء الشائعة وطريقة إصلاحها

| الرسالة | السبب | الحل |
|---|---|---|
| `GatedRepoAccessError: … is gated` | Llama أو Gemma أو Jais | أنشئ حسابًا، اقبل الترخيص من صفحة النموذج، ثم ضع `HF_TOKEN` (Read) في Colab Secrets |
| `RepoUnavailableError` | المستودع حُذف أو أصبح خاصًا أو تغير اسمه | `discover --refresh` يكشف الاسم الجديد؛ نسختك المؤرشفة تبقى صالحة |
| `Storage check failed: … per-run limit` | الطلب أكبر من `max_download_gb` | اختر ملفات أقل عبر `--include` أو استخدم `--force` |
| `Storage check failed: Not enough free space` | Drive ممتلئ | حرر مساحة يدويًا؛ النظام لا يحذف شيئًا |
| `allow_patterns matched no files` | النمط لا يطابق أسماء الملفات (حالة الأحرف مهمة: `Q4_K_M` ≠ `q4_k_m`) | شغّل `plan` بدون `--include` لترى الأسماء |
| حالة `downloading` عالقة | انقطعت الجلسة | أعد تشغيل نفس أمر `archive` ليُستكمل التحميل |
| `corrupted` | ملف تالف | أعد `archive`؛ الملف غير المطابق يُعاد تحميله |
| HTTP 429 | حد الطلبات (أقل للمستخدم بدون حساب) | إعادة المحاولة تلقائية؛ إنشاء حساب يرفع الحد |
