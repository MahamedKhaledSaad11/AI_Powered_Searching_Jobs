from __future__ import annotations

import re
from dataclasses import dataclass

ARABIC_DIACRITICS = re.compile(r"[\u0617-\u061A\u064B-\u0652\u0670]")


def normalize_text(text: str) -> str:
    """Normalize Arabic and English text for resilient keyword matching."""
    if not text:
        return ""
    t = text.lower()
    t = ARABIC_DIACRITICS.sub("", t)
    t = re.sub(r"[أإآٱ]", "ا", t)
    t = t.replace("ة", "ه").replace("ى", "ي").replace("ـ", "")
    t = re.sub(r"\s+", " ", t).strip()
    return t


# Strong CV / OCR / ML / Data Science / Analytical NLP & Speech signals.
# If ANY of these appear, the job ALWAYS advances to Stage 2 (detail fetch + LLM)
# even if generic web/mobile/report words also appear (protects Hybrid CV/ML projects).
STRONG_POSITIVE_PATTERNS: list[tuple[str, str]] = [
    (r"\bcomputer\s*vision\b", "Computer Vision"),
    (r"\bopencv\b|\byolo\w*|\bdetectron\b|\bmediapipe\b|\bsegment\w*\b|\bocr\b", "CV / OCR"),
    (r"\bobject\s*detect\w*|\bface\s*recog\w*|\bimage\s*process\w*|\bvideo\s*analy\w*", "CV"),
    (r"\bplate\s*recog\w*|\banpr\b|\balpr\b|\bpose\s*estimat\w*|\bdeepfake\b", "CV"),
    (r"\bpytorch\b|\btensorflow\b|\bkeras\b|\bscikit[\s-]*learn\b|\bsklearn\b|\bxgboost\b|\blightgbm\b", "ML / DL"),
    (r"\bmachine\s*learning\b|\bdeep\s*learning\b|\bdata\s*scien\w*|\bneural\s*net\w*", "ML / DL"),
    (r"\bwhisper\b|\bspeech[\s-]*to[\s-]*text\b|\btext[\s-]*to[\s-]*speech\b|\basr\b|\bstt\b|\btts\b", "Speech"),
    (r"\bsentiment\s*analy\w*|\btext\s*classif\w*|\bnlp\b|\bbert\b|\btime[\s-]*series\b", "NLP / ML"),
    (r"رؤيه\s*حاسوب|الرؤيه\s*الحاسوب|رؤيه\s*حاسوبيه|معالجه\s*الصور|معالجه\s*صور|تحليل\s*الصور|تحليل\s*صور", "معالجة صور / CV"),
    (r"تحليل\s*فيديو|تحليل\s*الفيديو|كشف\s*الاشياء|كشف\s*الأشياء|تتبع\s*الكائنات|تتبع\s*الحركه", "تحليل فيديو / CV"),
    (r"التعرف\s*علي\s*الوجوه|التعرف\s*علي\s*الوجه|بصمه\s*الوجه|لوحات\s*السيارات|قراءه\s*اللوحات", "تعرف على الوجوه/اللوحات"),
    (r"قراءه\s*العداد|قراءه\s*الفواتير|استخراج\s*البيانات\s*من\s*الصور|استخراج\s*النص\s*من\s*الصور|مسح\s*ضوئي\s*ذكي", "OCR"),
    (r"صور\s*طبيه|اشعه\s*سينيه|الاشعه|تشخيص\s*من\s*الصور|كاميرا\s*مراقبه|كاميرات\s*مراقبه|كاميرا\s*ذكيه", "CV تطبيقي"),
    (r"تعلم\s*الاله|تعلم\s*الي|التعلم\s*الالي|التعلم\s*العميق|تعلم\s*عميق|شبكه\s*عصبيه|شبكات\s*عصبيه", "ML / DL"),
    (r"علم\s*البيانات|نموذج\s*تنبؤ|نموذج\s*تصنيف|تدريب\s*نموذج|خوارزميه\s*تصنيف|تحليل\s*المشاعر|معالجه\s*اللغه\s*الطبيعيه", "ML / NLP"),
    (r"تحويل\s*الصوت\s*الي\s*نص|تحويل\s*الصوت\s*لنص|التعرف\s*علي\s*الصوت|تفريغ\s*صوتي\s*الي", "Speech AI"),
]

# Soft tech signals that shouldn't be hard-rejected as pure web/design noise
SOFT_POSITIVE_PATTERNS: list[str] = [
    r"\bpython\b|بايثون",
    r"\bdataset\b|\bmodel\b|موديل|خوارزمي",
    r"ذكاء\s*اصطناع|\bai\b|\bml\b",
    r"كاميرا|تتبع|كشف|تنبؤ|تصنيف\s*بيانات|استخراج\s*بيانات",
]

# Pure Generative AI / Chatbot / Automation patterns (ONLY rejected when NO strong CV/ML signal exists)
GENAI_REJECT_PATTERNS: list[tuple[str, str]] = [
    (r"شات\s*بوت|تشات\s*بوت|\bchatbot\b|بوت\s*واتس|بوت\s*واتساب|بوت\s*رد\s*الي|بوت\s*خدمه\s*عملاء", "استبعاد: شات بوت / Generative AI"),
    (r"\bn8n\b|\bmake\.com\b|\bzapier\b|\blangchain\b|\bllamaindex\b|\brag\b", "استبعاد: أتمتة أو RAG (Generative AI)"),
    (r"\bchatgpt\b|\bopenai\s*api\b|\bclaude\s*api\b|\bprompt\s*engineer|هندسه\s*اوامر|\bai\s*agent\b|وكيل\s*ذكاء|وكلاء\s*ذكاء", "استبعاد: LLM / AI Agent (Generative AI)"),
    (r"\bmidjourney\b|توليد\s*صور|انشاء\s*صور\s*بالذكاء|توليد\s*فيديو|فيديو\s*بالذكاء|مقالات\s*بالذكاء|كتابه\s*محتوي\s*بالذكاء|تعليق\s*صوتي\s*بالذكاء", "استبعاد: توليد محتوى/وسائط بالـ AI"),
]

# Unambiguous non-AI / non-CV freelance noise (ONLY rejected if NO strong OR soft positive signal exists)
NON_AI_NOISE_PATTERNS: list[tuple[str, str]] = [
    (r"ووردبريس|\bwordpress\b|\bwoocommerce\b|ووكومرس|\belementor\b|اليمنتور", "استبعاد: موقع ووردبريس تقليدي"),
    (r"متجر\s*سله|منصه\s*سله|متجر\s*زد|شوبيفاي|\bshopify\b|متجر\s*الكتروني", "استبعاد: متجر إلكتروني تقليدي"),
    (r"تصميم\s*شعار|تصميم\s*لوجو|\blogo\b|هويه\s*بصريه|فوتوشوب|انفوجرافيك|موشن\s*جرافيك|تصميم\s*سوشيال|تصميم\s*بوست|تصميم\s*بنر|تصميم\s*بروشور", "استبعاد: تصميم جرافيك"),
    (r"مونتاج|تحرير\s*فيديو|مقطع\s*ريلز|تعديل\s*فيديو|تعليق\s*صوتي|فويس\s*اوفر|\bvoice\s*over\b", "استبعاد: مونتاج أو تعليق صوتي"),
    (r"ترجمه\s*مقال|ترجمه\s*ملف|ترجمه\s*نصوص|ترجمه\s*احترافيه|كتابه\s*مقالات|كتابه\s*محتوي|تفريغ\s*محاضرات|ادخال\s*بيانات|سيره\s*ذاتيه|\bseo\b|باك\s*لينك|تحسين\s*محركات", "استبعاد: كتابة أو ترجمة أو SEO"),
    (r"اعلانات\s*مموله|حمله\s*اعلانيه|فيسبوك\s*ادز|سناب\s*شات|تيك\s*توك|اداره\s*حسابات\s*التواصل|تسويق\s*الكتروني|شراء\s*حساب|متابعين", "استبعاد: تسويق وإعلانات"),
    (r"صفحه\s*هبوط|\blanding\s*page\b|موقع\s*تعريفي|تعديل\s*قالب|نقل\s*استضافه|ربط\s*بوابه\s*دفع|اصلاح\s*اخطاء\s*موقع", "استبعاد: تطوير ويب تقليدي"),
    (r"\blaravel\b|لارافيل|\bphp\b|\bflutter\b|فلاتر|\breact\s*native\b|\bangular\b|\bvue\.?js\b|\bnext\.?js\b|\bnode\.?js\b", "استبعاد: برمجة ويب/موبايل بدون مؤشر AI/CV"),
]


# Negated AI phrases (e.g., "بدون ذكاء اصطناعي" / "without AI") stripped before soft checks
NEGATED_AI_PATTERN = re.compile(
    r"(?:بدون|من\s*غير|بلا|لا\s*اريد|لا\s*نريد)\s*(?:استخدام\s*)?(?:ال)?ذكاء\s*(?:ال)?اصطناع\w*"
    r"|(?:without|no)\s+ai\b"
)


@dataclass(frozen=True)
class PrefilterDecision:
    is_candidate: bool
    reason_ar: str


def evaluate_prefilter(title: str, snippet: str = "") -> PrefilterDecision:
    """
    Stage 1 fast gatekeeper executed on listing-page metadata (before fetching detail pages).
    Designed for High Recall on CV / OCR / ML / Data Science / Analytical NLP & Speech.
    """
    text = normalize_text(f"{title} {snippet}")
    if not text:
        return PrefilterDecision(False, "استبعاد: عنوان فارغ")

    # Strip negated AI disclaimers ("بدون ذكاء اصطناعي") so they don't trigger soft AI matches
    text_no_neg_ai = NEGATED_AI_PATTERN.sub(" ", text)

    # 1. Strong CV / ML / OCR / Speech signal ALWAYS wins -> send to Stage 2 detail fetch + LLM
    for pattern, label in STRONG_POSITIVE_PATTERNS:
        if re.search(pattern, text_no_neg_ai):
            return PrefilterDecision(True, f"مرشح قوي ({label})")

    # 2. Pure GenAI / Chatbot / n8n / AI-Content without any CV/ML positive signal -> reject early
    for pattern, reason in GENAI_REJECT_PATTERNS:
        if re.search(pattern, text_no_neg_ai):
            return PrefilterDecision(False, reason)

    # 3. Soft tech signal (Python, AI, ML, camera, dataset, model) -> keep for detail fetch + LLM
    for pattern in SOFT_POSITIVE_PATTERNS:
        if re.search(pattern, text_no_neg_ai):
            return PrefilterDecision(True, "مرشح مبدئي للفحص العميق")

    # 4. Obvious non-AI freelance noise (WordPress, logo, translation, marketing, pure CRUD) -> reject early
    for pattern, reason in NON_AI_NOISE_PATTERNS:
        if re.search(pattern, text_no_neg_ai):
            return PrefilterDecision(False, reason)

    # 5. Ambiguous tech/programming posts with no obvious noise markers pass to Stage 2
    return PrefilterDecision(True, "مرشح غامض يستحق فحص الوصف الكامل")
