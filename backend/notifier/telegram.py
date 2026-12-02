from __future__ import annotations

import html
import logging
import re

import httpx

from backend.config import Settings
from backend.models import EvaluationResult, JobDetailItem

logger = logging.getLogger(__name__)

PLATFORM_AR = {
    "mostaql": "مستقل",
    "khamsat": "خمسات (طلبات غير موجودة)",
}


def format_job_message(job: JobDetailItem, evaluation: EvaluationResult) -> str:
    platform_label = PLATFORM_AR.get(job.platform, job.platform)
    if evaluation.score >= 8:
        badge = f"🎯 <b>تطابق مؤكد ({evaluation.score}/10)</b>"
    else:
        badge = f"🧐 <b>تطابق محتمل ({evaluation.score}/10)</b>"

    title = html.escape(job.title.strip())
    category = html.escape(evaluation.category)
    summary = html.escape(
        evaluation.summary_ar.strip() or (job.snippet or job.description)[:200]
    )
    url = html.escape(job.url.strip(), quote=True)

    lines: list[str] = [
        f"{badge} | <b>{html.escape(platform_label)}</b>",
        f"🏷️ <b>التصنيف:</b> {category}",
        "",
        f"📌 <b>{title}</b>",
        "",
        "📝 <b>الملخص:</b>",
        summary,
    ]

    meta_lines: list[str] = []
    if job.budget.strip():
        meta_lines.append(f"💰 <b>الميزانية:</b> {html.escape(job.budget.strip())}")

    stats_parts: list[str] = []
    if job.offers_count.strip():
        stats_parts.append(f"👥 <b>العروض/الردود:</b> {html.escape(job.offers_count.strip())}")
    if job.hire_rate.strip():
        stats_parts.append(f"📊 <b>معدل التوظيف:</b> {html.escape(job.hire_rate.strip())}")
    if stats_parts:
        meta_lines.append(" | ".join(stats_parts))

    if job.posted_at_text.strip():
        meta_lines.append(f"🕒 <b>وقت النشر:</b> {html.escape(job.posted_at_text.strip())}")

    if meta_lines:
        lines.append("")
        lines.extend(meta_lines)

    lines.extend(["", f"🔗 <a href=\"{url}\">فتح المشروع مباشرة</a>"])
    return "\n".join(lines)


def format_system_alert(title: str, details: str) -> str:
    return (
        f"⚠️ <b>تنبيه من رادار الوظائف</b>\n\n"
        f"<b>{html.escape(title)}</b>\n"
        f"{html.escape(details)}"
    )


async def send_telegram_html(
    text: str,
    settings: Settings,
    client: httpx.AsyncClient | None = None,
) -> bool:
    if not settings.is_telegram_configured:
        logger.warning("Telegram is not configured (.env missing token or chat_id).")
        return False

    owns_client = client is None
    http = client or httpx.AsyncClient()
    url = f"https://api.telegram.org/bot{settings.telegram_bot_token}/sendMessage"
    payload = {
        "chat_id": settings.telegram_chat_id,
        "text": text,
        "parse_mode": "HTML",
        "disable_web_page_preview": True,
    }
    try:
        resp = await http.post(url, json=payload, timeout=15.0)
        resp.raise_for_status()
        return True
    except Exception as exc:
        safe_err = re.sub(r"/bot[^/\s]+/", "/bot***/", str(exc))
        logger.error("Failed to send Telegram message: %s", safe_err)
        return False
    finally:
        if owns_client:
            await http.aclose()
