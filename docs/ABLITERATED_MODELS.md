# Abliterated Models — الاكتشاف والأرشفة الكاملة

هذا القسم يضيف إلى النظام محركًا لاكتشاف نماذج *Abliterated* من Hugging Face، والتحقق منها،
وأرشفة **مستودعاتها كاملة** في Google Drive، مع لوحة تحكم وتقارير.

القائمة الموثّقة بالأرقام: [ABLITERATED_CATALOG.md](ABLITERATED_CATALOG.md).

---

## 1. ما هو نموذج Abliterated؟

*Abliteration* تقنية تعدّل أوزان نموذج مفتوح لإزالة "اتجاه الرفض" (Refusal direction) منه، اعتمادًا على
البحث: Arditi et al., 2024, *Refusal in Language Models Is Mediated by a Single Direction*.
النتيجة نموذج يجيب على طلبات كان النموذج الأصلي يرفضها.

* الشخص الذي ينشر النسخة المعدّلة **ليس** المطوّر الأصلي (مثل Meta أو Google أو Qwen).
* غالبًا تُنشر الأوزان الأصلية الدقة (Safetensors / BF16 / FP16 / FP32) في مستودع،
  والنسخ المضغوطة (GGUF) في مستودع آخر لناشر مختلف. النظام يعامل كل مستودع على حدة
  ويربطهما بالنموذج الأصلي نفسه (جدول `model_links` في السجل).

## 2. المخاطر وقيود الموثوقية

| الخطر | التفاصيل | ما يفعله النظام |
|---|---|---|
| إزالة الحماية | النموذج قد يولّد محتوى ضارًا أو غير قانوني عند طلبه | تحذير في لوحة التحكم و`ABLITERATION_NOTICE.md` داخل كل مجلد |
| انخفاض الجودة | الـ Abliteration قد يضعف التفكير والدقة واتباع التعليمات | يُوثّق كقيد؛ لا توجد نتائج تقييم مضمّنة في المشروع |
| ضغط إضافي | GGUF مصدر ثانٍ ومستقل لفقد الجودة، خاصة Q2/Q3 | تُعرض مستويات الضغط لكل مستودع |
| ناشر غير موثّق | أي حساب يستطيع رفع نسخة باسم مشابه | تصنيف الناشر: `trusted-abliterator` / `trusted-quantizer` / `community-unverified`؛ النتائج غير الموثّقة لا تدخل القائمة تلقائيًا |
| كود داخل المستودع | بعض المستودعات تحتوي ملفات `.py` (مثل `modeling_phi3.py`) | تُحفظ كملفات فقط ولا تُنفّذ أبدًا، ولا يُستخدم `trust_remote_code` |
| الترخيص | تراخيص الأصل تبقى سارية حتى لو كان المستودع المعدّل غير مقيد (Llama 3.1، Gemma) | عمود `gating_dropped` في المقارنة، وحفظ `README` و`LICENSE` مع الأوزان |
| تغيّر المستودع | قد يُحدّث الناشر الملفات أو يحذفها | التحميل مثبت على commit موثّق؛ `verify` يكشف أي تغيير؛ الإصدارات القديمة لا تُحذف |

> سلامة الملفات (SHA256) تثبت أن الملف مطابق لما على Hugging Face، **ولا** تثبت أن النموذج آمن أو صحيح.
> المسؤولية عن أي استخدام لهذه الأوزان تقع على المستخدم.

## 3. التراخيص والإسنادات

* يُحفظ `README.md` (بطاقة النموذج) وأي `LICENSE*` من المستودع كما هي داخل مجلد الأرشفة.
* `ABLITERATION_NOTICE.md` يوثّق: المستودع، الـ commit، الناشر، النموذج الأصلي، الترخيص المعلن
  ورابطه، ترخيص الأصل، والملفات البرمجية غير المنفّذة.
* حالات خاصة موثّقة في القائمة:
  * **Llama 3.1** و**Gemma 3**: الأصل مقيد (`gated: manual`)، والنسخة المعدّلة غير مقيدة؛ شروط Meta وGoogle تبقى سارية.
  * **DeepSeek-R1-Distill-Qwen-7B abliterated**: الترخيص غير معلن في بيانات المستودع؛ الملف `LICENSE` (MIT) موجود فيه.
  * **Qwen3-8B abliterated** و**Llama 3.1 abliterated**: لا يوجد ملف `LICENSE` في المستودع، والبطاقة تشير إلى ترخيص الأصل.
* النظام لا يتجاوز أي قيد وصول: المستودعات المقيدة تتطلب حسابًا قَبِل الترخيص وتوكن في Colab Secrets.

## 4. هيكلة الحفظ في Google Drive

```
/content/drive/MyDrive/AI-Archive/Abliterated-Models/
└── <Family>/                    Qwen | Llama | DeepSeek | Gemma | Mistral | Phi
    └── <Developer>/             huihui-ai | mlabonne | mradermacher | failspy ...
        └── <repo-name>/
            └── <commit[:12]>/   كل إصدار في مجلد مستقل — التحديث لا يستبدل القديم
                ├── *.safetensors / *.gguf (كل مستويات الضغط)
                ├── config.json, tokenizer*, chat_template*, ...
                ├── README.md, LICENSE*
                ├── SHA256.txt, MANIFEST.json, ARCHIVE_INFO.json, MODEL_INFO.md
                └── ABLITERATION_NOTICE.md
```

## 5. سير العمل

```mermaid
flowchart LR
    A[discover<br/>بحث Hub لكل عائلة] --> B[مراجعة بشرية<br/>وإضافة للقائمة]
    B --> C[verify<br/>commit · ترخيص · حجم]
    C --> D[plan<br/>قائمة التحميل + المساحة]
    D --> E{موافقة صريحة<br/>--approve-gb}
    E -- لا --> D
    E -- نعم --> F[archive<br/>مستودع كامل · commit مثبت]
    F --> G[SHA256 + وثائق<br/>+ ABLITERATION_NOTICE]
    G --> H[(SQLite registry<br/>+ model_links)]
    H --> I[report / versions / progress]
```

### الأوامر (CLI)

```bash
python -m ai_archive abliterated discover [--family Qwen] [--query "8B"]   # مرشحون من Hub (لا تحميل)
python -m ai_archive abliterated verify                                   # تحقق مباشر من القائمة
python -m ai_archive abliterated compare                                  # الأصلي مقابل المعدّل
python -m ai_archive abliterated plan --group phi-3-mini-128k-instruct    # القائمة + الأحجام + المساحة
python -m ai_archive abliterated archive --group phi-3-mini-128k-instruct --approve-gb 23.17
python -m ai_archive abliterated progress --group phi-3-mini-128k-instruct
python -m ai_archive abliterated versions
python -m ai_archive abliterated report                                   # CSV / Excel / JSON / Markdown
```

* `--role weights` أو `--role gguf` لاختيار نوع المستودع، والافتراضي الاثنان.
* `--latest` يؤرشف آخر نسخة `main` بدل الـ commit الموثّق، ويحفظها في مجلد إصدار جديد.
* بدون `--approve-gb` (أو برقم أقل من حجم التحميل الفعلي) **لا يبدأ أي تحميل**.
* الموافقة الصريحة تحل محل حد `max_download_gb` لكل دفعة، لكن فحص المساحة الحرة والاحتياطي (`reserve_gb`) يبقى إلزاميًا.

### الاستكمال وعدم إعادة التحميل

* الملف الموجود بالحجم الصحيح لا يُحمّل مرة أخرى.
* الملف الذي فشل التحقق منه سابقًا يُعاد تحميله فقط هو.
* التحميل المنقطع يُستكمل من ملفات `.incomplete` التي يحتفظ بها `huggingface_hub`،
  و`progress` يقرأ هذه الملفات من القرص فيُظهر النسبة الحقيقية حتى بعد انقطاع الجلسة.
* فشل مستودع في الدفعة لا يوقف بقية المستودعات.

## 6. لوحة التحكم — تبويب Abliterated Models

البحث والتصفية حسب العائلة والدور، والنماذج المتاحة مع حالة الأرشفة، ومقارنة الأصلي بالمعدّل،
وأحجام المستودعات، والتراخيص، والإصدارات المؤرشفة. وفيه أيضًا: حساب قائمة التحميل، وحقل الموافقة على الحجم،
وزر "تحميل المستودعات كاملة"، ومؤشر تقدم لكل مستودع، والتحقق من سلامة الملفات (SHA256)،
والبحث في Hub عن مرشحين جدد، وتصدير التقرير.
كل الأرقام تأتي من القائمة الموثّقة أو من السجل أو من القرص، ولا توجد أرقام تقديرية.

## 7. إضافة نموذج جديد إلى القائمة

1. شغّل `discover` وراجع بطاقة النموذج وترخيصه والناشر.
2. أضف مجموعة إلى `data/abliterated_catalog.yaml` (الأصل + مستودع الأوزان + مستودع GGUF) مع
   `revision_checked` وأحجام الملفات من `https://huggingface.co/api/models/<repo>?blobs=true`.
3. شغّل `python scripts/render_abliterated_md.py` ثم `pytest` (الاختبار يتحقق من اكتمال القائمة واتساقها).
