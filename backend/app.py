from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
from typing import Any

import httpx
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.config import LOG_PATH, Settings, get_settings
from backend.database import JobDatabase
from backend.filters.llm_judge import evaluate_job
from backend.filters.prefilter import evaluate_prefilter
from backend.models import (
    IngestItemOutcome,
    IngestRequest,
    IngestResponse,
    PrefilterRequest,
    PrefilterResponse,
    SystemAlertRequest,
)
from backend.notifier.telegram import (
    format_job_message,
    format_system_alert,
    send_telegram_html,
)


def _configure_logging() -> None:
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    root = logging.getLogger()
    if root.handlers:
        return
    root.setLevel(logging.INFO)
    fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")

    stream_handler = logging.StreamHandler()
    stream_handler.setFormatter(fmt)
    file_handler = RotatingFileHandler(
        LOG_PATH, maxBytes=2 * 1024 * 1024, backupCount=3, encoding="utf-8"
    )
    file_handler.setFormatter(fmt)

    root.addHandler(stream_handler)
    root.addHandler(file_handler)

    # Prevent httpx from logging full URLs containing ?key=... or /bot<TOKEN>/
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)


logger = logging.getLogger("radar")


def create_app(
    settings: Settings | None = None,
    http_client: httpx.AsyncClient | None = None,
) -> FastAPI:
    _configure_logging()
    cfg = settings or get_settings()
    db = JobDatabase(cfg.db_path)

    app = FastAPI(title="AI Freelance Job Radar Agent", version="1.0.0")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.state.settings = cfg
    app.state.db = db
    app.state.http_client = http_client

    @app.get("/api/health")
    async def health() -> dict[str, Any]:
        return {
            "status": "ok",
            "gemini_configured": cfg.has_gemini,
            "groq_configured": cfg.has_groq,
            "telegram_configured": cfg.is_telegram_configured,
            "min_score": cfg.min_score,
            "stats_today": db.get_stats_today(),
        }

    @app.get("/api/dashboard")
    async def dashboard() -> dict[str, Any]:
        return {
            "status": "ok",
            "gemini_configured": cfg.has_gemini,
            "groq_configured": cfg.has_groq,
            "telegram_configured": cfg.is_telegram_configured,
            "stats_today": db.get_stats_today(),
            "recent_rejected": db.get_recent_rejected(limit=10),
            "recent_notified": db.get_recent_notified(limit=10),
        }

    @app.post("/api/prefilter", response_model=PrefilterResponse)
    async def prefilter_jobs(req: PrefilterRequest) -> PrefilterResponse:
        ids = [item.external_id for item in req.items]
        seen = db.get_seen_ids(req.platform, ids)

        already_seen: list[str] = []
        rejected: list[str] = []
        candidates: list[str] = []

        for item in req.items:
            if item.external_id in seen:
                already_seen.append(item.external_id)
                continue

            decision = evaluate_prefilter(item.title, item.snippet)
            if not decision.is_candidate:
                db.save_job(
                    platform=req.platform,
                    external_id=item.external_id,
                    url=item.url,
                    title=item.title,
                    snippet=item.snippet,
                    budget=item.budget,
                    offers_count=item.offers_count,
                    posted_at_text=item.posted_at_text,
                    status="rejected_prefilter",
                    category="Excluded",
                    score=0,
                    reason_ar=decision.reason_ar,
                    llm_provider="prefilter",
                )
                rejected.append(item.external_id)
            else:
                candidates.append(item.external_id)

        logger.info(
            "[PREFILTER] %s -> total=%d seen=%d rejected=%d candidates=%d",
            req.platform,
            len(req.items),
            len(already_seen),
            len(rejected),
            len(candidates),
        )
        return PrefilterResponse(
            already_seen_ids=already_seen,
            rejected_ids=rejected,
            candidate_ids=candidates,
        )

    @app.post("/api/ingest", response_model=IngestResponse)
    async def ingest_jobs(req: IngestRequest) -> IngestResponse:
        ids = [item.external_id for item in req.items]
        seen = db.get_seen_ids(req.platform, ids)

        outcomes: list[IngestItemOutcome] = []
        notified_count = 0
        rejected_count = 0

        for item in req.items:
            if item.external_id in seen:
                continue

            evaluation = await evaluate_job(item, cfg, client=app.state.http_client)
            should_notify = evaluation.is_match and evaluation.score >= cfg.min_score

            sent = False
            if should_notify:
                message = format_job_message(item, evaluation)
                sent = await send_telegram_html(message, cfg, client=app.state.http_client)
                status = "notified" if sent else "matched_unsent"
                notified_count += 1 if sent else 0
            else:
                status = "rejected_llm"
                rejected_count += 1

            db.save_job(
                platform=req.platform,
                external_id=item.external_id,
                url=item.url,
                title=item.title,
                snippet=item.snippet,
                description=item.description,
                budget=item.budget,
                offers_count=item.offers_count,
                hire_rate=item.hire_rate,
                posted_at_text=item.posted_at_text,
                status=status,
                category=evaluation.category,
                score=evaluation.score,
                summary_ar=evaluation.summary_ar,
                reason_ar=evaluation.reason_ar,
                llm_provider=evaluation.provider,
            )

            outcomes.append(
                IngestItemOutcome(
                    external_id=item.external_id,
                    title=item.title,
                    status=status,
                    score=evaluation.score,
                    category=evaluation.category,
                    reason_ar=evaluation.reason_ar,
                    notified=sent,
                )
            )

        logger.info(
            "[INGEST] %s -> processed=%d notified=%d rejected=%d",
            req.platform,
            len(outcomes),
            notified_count,
            rejected_count,
        )
        return IngestResponse(
            processed=len(outcomes),
            notified=notified_count,
            rejected=rejected_count,
            outcomes=outcomes,
        )

    @app.post("/api/system-alert")
    async def system_alert(req: SystemAlertRequest) -> dict[str, Any]:
        if not db.can_send_system_alert(req.alert_key, cfg.alert_cooldown_minutes):
            return {"sent": False, "reason": "cooldown_active"}

        msg = format_system_alert(req.title, req.details)
        sent = await send_telegram_html(msg, cfg, client=app.state.http_client)
        if sent:
            db.record_system_alert(req.alert_key, f"{req.title}: {req.details}")
        return {"sent": sent}

    @app.post("/api/test-telegram")
    async def test_telegram() -> dict[str, Any]:
        msg = (
            "✅ <b>اختبار اتصال رادار الوظائف ناجح!</b>\n\n"
            "البوت جاهز لإرسال إشعارات وظائف <b>Computer Vision</b> و<b>Machine Learning</b> "
            "من مستقل وخمسات فور نشرها."
        )
        sent = await send_telegram_html(msg, cfg, client=app.state.http_client)
        return {"sent": sent, "telegram_configured": cfg.is_telegram_configured}

    return app


app = create_app()
