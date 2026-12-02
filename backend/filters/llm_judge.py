from __future__ import annotations

import json
import logging
import re
from typing import Any

import httpx

from backend.config import Settings
from backend.filters.prefilter import (
    GENAI_REJECT_PATTERNS,
    STRONG_POSITIVE_PATTERNS,
    normalize_text,
)
from backend.models import EvaluationResult, JobDetailItem

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """أنت خبير هندسة ذكاء اصطناعي ورؤية حاسوبية، ومهمتك تقييم إعلانات مشاريع العمل الحر من مواقع (مستقل وخمسات) لصالح مهندس متخصص في:
1. Computer Vision (معالجة الصور والفيديو، كشف وتتبع الأجسام، YOLO، OpenCV، التعرف على الوجوه أو لوحات السيارات، الصور الطبية، كاميرات المراقبة الذكية، وكذلك مشاريع OCR واستخراج البيانات من المستندات والفواتير والهويات).
2. Classical & Deep Machine Learning / Data Science (بناء وتدريب نماذج التوقع والتصنيف والانحدار، تحليل البيانات التنبؤي، أنظمة التوصية، الشبكات العصبية، PyTorch/TensorFlow/Scikit-learn/XGBoost).
3. Analytical NLP & Speech (تحويل الصوت إلى نص STT/Whisper، تحويل النص لصوت TTS، تصنيف النصوص وتحليل المشاعر والكيانات NER بدون شات بوت).
4. المشاريع الهجينة (Hybrid) التي يكون جوهرها الأساسي Computer Vision أو ML حتى لو ذُكر فيها جزء ثانوي بسيط لكتابة تقرير بالذكاء الاصطناعي.

قواعد القبول والاستبعاد الصارمة:
- يُقبل المشروع بأي ميزانية أو حجم، بما في ذلك المشاريع الصغيرة أو مشاريع التخرج والواجبات الجامعية إذا كانت ضمن التخصصات الأربعة أعلاه.
- يُرفض تماماً (is_match=false، score بين 0 و 3) أي مشروع يكون جوهره الأساسي Generative AI أو LLMs: مثل بناء شات بوت، أنظمة RAG، وكلاء ذكاء اصطناعي (AI Agents)، أتمتة n8n/Make/Zapier، ربط ChatGPT/Claude API للرد على العملاء، هندسة الأوامر (Prompt Engineering).
- يُرفض تماماً أي مشروع غير برمجي يعتمد على أدوات AI (مثل كتابة مقالات، توليد صور/فيديوهات ترويجية بـ Midjourney أو Sora، تعليق صوتي ترويجي).
- يُرفض أي مشروع برمجة ويب/موبايل تقليدي أو تحليل بيانات إكسل بسيط لا يتطلب بناء أو دمج نماذج CV أو ML أو NLP/Speech.
- لاحظ أن بعض العملاء العرب يصفون مهام Computer Vision بلغة عامية غير تقنية (مثل: "برنامج يتعرف على العداد من الكاميرا" أو "تطبيق يفحص جودة المنتج بالصورة")؛ هذه مشاريع CV حقيقية يجب قبولها!

أعد النتيجة بصيغة JSON صالحة فقط بدون أي نص خارج JSON، وبالحقول التالية حصراً:
{
  "is_match": true أو false,
  "category": واحدة من ("Computer Vision", "ML / Data Science", "NLP / Speech", "Excluded"),
  "score": رقم صحيح من 0 إلى 10 (8-10 تطابق مؤكد، 6-7 تطابق محتمل/غامض يستحق المراجعة، 0-5 مرفوض),
  "summary_ar": "ملخص عملي دقيق من سطرين بالعربية يوضح ماذا يريد العميل تقنياً بالضبط",
  "reason_ar": "سبب مختصر من جملة واحدة لقرار القبول أو الاستبعاد"
}"""


def _build_user_prompt(job: JobDetailItem) -> str:
    skills_text = "، ".join(job.skills) if job.skills else "غير محددة"
    body = job.description.strip() or job.snippet.strip() or "لا يوجد وصف إضافي"
    return (
        f"المنصة: {job.platform}\n"
        f"العنوان: {job.title}\n"
        f"المهارات المذكورة: {skills_text}\n"
        f"الميزانية: {job.budget or 'غير محددة'}\n"
        f"الوصف:\n{body[:3500]}"
    )


def _extract_json_object(raw_text: str) -> dict[str, Any]:
    cleaned = raw_text.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)
        if not match:
            raise
        return json.loads(match.group(0))


def _parse_llm_payload(data: dict[str, Any], provider: str, min_score: int) -> EvaluationResult:
    raw_score = data.get("score", 0)
    try:
        score = max(0, min(10, int(round(float(raw_score)))))
    except (TypeError, ValueError):
        score = 0

    category = str(data.get("category", "Excluded")).strip() or "Excluded"
    allowed_categories = {"Computer Vision", "ML / Data Science", "NLP / Speech", "Excluded"}
    if category not in allowed_categories:
        category = "Excluded" if score < min_score else "ML / Data Science"

    is_match = bool(data.get("is_match", False)) and score >= min_score and category != "Excluded"
    summary_ar = str(data.get("summary_ar", "")).strip()
    reason_ar = str(data.get("reason_ar", "")).strip()

    return EvaluationResult(
        is_match=is_match,
        category=category if is_match else "Excluded",
        score=score,
        summary_ar=summary_ar,
        reason_ar=reason_ar or ("مطابق للتخصص" if is_match else "خارج نطاق التخصص"),
        provider=provider,
    )


async def _call_gemini(
    client: httpx.AsyncClient,
    job: JobDetailItem,
    settings: Settings,
) -> EvaluationResult:
    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{settings.gemini_model}:generateContent"
    )
    payload = {
        "system_instruction": {"parts": [{"text": SYSTEM_PROMPT}]},
        "contents": [{"role": "user", "parts": [{"text": _build_user_prompt(job)}]}],
        "generationConfig": {
            "temperature": 0.1,
            "responseMimeType": "application/json",
        },
    }
    resp = await client.post(
        url,
        params={"key": settings.gemini_api_key},
        json=payload,
        timeout=20.0,
    )
    resp.raise_for_status()
    body = resp.json()
    text = body["candidates"][0]["content"]["parts"][0]["text"]
    parsed = _extract_json_object(text)
    return _parse_llm_payload(parsed, f"gemini:{settings.gemini_model}", settings.min_score)


async def _call_groq(
    client: httpx.AsyncClient,
    job: JobDetailItem,
    settings: Settings,
) -> EvaluationResult:
    url = "https://api.groq.com/openai/v1/chat/completions"
    payload = {
        "model": settings.groq_model,
        "temperature": 0.1,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": _build_user_prompt(job)},
        ],
    }
    resp = await client.post(
        url,
        headers={
            "Authorization": f"Bearer {settings.groq_api_key}",
            "Content-Type": "application/json",
        },
        json=payload,
        timeout=20.0,
    )
    resp.raise_for_status()
    body = resp.json()
    text = body["choices"][0]["message"]["content"]
    parsed = _extract_json_object(text)
    return _parse_llm_payload(parsed, f"groq:{settings.groq_model}", settings.min_score)


def evaluate_keyword_fallback(job: JobDetailItem, min_score: int = 6) -> EvaluationResult:
    """
    Deterministic backup scorer used if Gemini and Groq APIs are unavailable or unconfigured.
    """
    full_text = normalize_text(
        f"{job.title} {' '.join(job.skills)} {job.description or job.snippet}"
    )

    matched_labels: list[str] = []
    for pattern, label in STRONG_POSITIVE_PATTERNS:
        if re.search(pattern, full_text):
            matched_labels.append(label)

    if matched_labels:
        # Categorize based on strongest matched label
        joined = " ".join(matched_labels)
        if any(k in joined for k in ("Computer Vision", "CV", "OCR", "صور", "فيديو", "الوجوه")):
            category = "Computer Vision"
        elif any(k in joined for k in ("Speech", "NLP")):
            category = "NLP / Speech"
        else:
            category = "ML / Data Science"

        score = min(9, 6 + len(matched_labels))
        snippet_preview = (job.description or job.snippet or job.title).strip()[:180]
        return EvaluationResult(
            is_match=score >= min_score,
            category=category,
            score=score,
            summary_ar=(
                "⚠️ [بدون ملخص AI مؤقتاً — تم التقييم بالكلمات المفتاحية]\n"
                f"{snippet_preview}"
            ),
            reason_ar=f"تطابق احتياطي مع: {', '.join(matched_labels[:3])}",
            provider="keyword_fallback",
        )

    for pattern, reason in GENAI_REJECT_PATTERNS:
        if re.search(pattern, full_text):
            return EvaluationResult(
                is_match=False,
                category="Excluded",
                score=1,
                summary_ar="",
                reason_ar=reason,
                provider="keyword_fallback",
            )

    return EvaluationResult(
        is_match=False,
        category="Excluded",
        score=2,
        summary_ar="",
        reason_ar="لم تتطابق الكلمات المفتاحية الاحتياطية مع CV أو ML",
        provider="keyword_fallback",
    )


def _redact_secrets(text: str) -> str:
    return re.sub(r"([?&]key=)[^&\s'\"]+", r"\1***", text)


async def evaluate_job(
    job: JobDetailItem,
    settings: Settings,
    client: httpx.AsyncClient | None = None,
) -> EvaluationResult:
    """Evaluate a job using Gemini -> Groq -> deterministic keyword fallback."""
    owns_client = client is None
    http = client or httpx.AsyncClient()
    try:
        if settings.has_gemini:
            try:
                return await _call_gemini(http, job, settings)
            except Exception as exc:
                logger.warning(
                    "Gemini evaluation failed (%s); trying fallback.",
                    _redact_secrets(str(exc)),
                )

        if settings.has_groq:
            try:
                return await _call_groq(http, job, settings)
            except Exception as exc:
                logger.warning(
                    "Groq evaluation failed (%s); using keyword fallback.",
                    _redact_secrets(str(exc)),
                )

        return evaluate_keyword_fallback(job, settings.min_score)
    finally:
        if owns_client:
            await http.aclose()
