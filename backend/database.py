from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _utc_iso(dt: datetime | None = None) -> str:
    return (dt or _utc_now()).isoformat()


class JobDatabase:
    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=15)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS jobs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    platform TEXT NOT NULL,
                    external_id TEXT NOT NULL,
                    url TEXT NOT NULL,
                    title TEXT NOT NULL,
                    snippet TEXT DEFAULT '',
                    description TEXT DEFAULT '',
                    budget TEXT DEFAULT '',
                    offers_count TEXT DEFAULT '',
                    hire_rate TEXT DEFAULT '',
                    posted_at_text TEXT DEFAULT '',
                    status TEXT NOT NULL,
                    category TEXT DEFAULT '',
                    score INTEGER DEFAULT 0,
                    summary_ar TEXT DEFAULT '',
                    reason_ar TEXT DEFAULT '',
                    llm_provider TEXT DEFAULT '',
                    created_at TEXT NOT NULL,
                    UNIQUE(platform, external_id)
                );

                CREATE INDEX IF NOT EXISTS idx_jobs_platform_ext
                    ON jobs(platform, external_id);
                CREATE INDEX IF NOT EXISTS idx_jobs_status_created
                    ON jobs(status, created_at DESC);

                CREATE TABLE IF NOT EXISTS system_alerts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    alert_key TEXT NOT NULL,
                    message TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_alerts_key_created
                    ON system_alerts(alert_key, created_at DESC);
                """
            )

    def get_seen_ids(self, platform: str, external_ids: list[str]) -> set[str]:
        if not external_ids:
            return set()
        placeholders = ",".join("?" for _ in external_ids)
        query = (
            f"SELECT external_id FROM jobs "
            f"WHERE platform = ? AND external_id IN ({placeholders})"
        )
        with self._connect() as conn:
            rows = conn.execute(query, [platform, *external_ids]).fetchall()
        return {row["external_id"] for row in rows}

    def save_job(
        self,
        *,
        platform: str,
        external_id: str,
        url: str,
        title: str,
        status: str,
        snippet: str = "",
        description: str = "",
        budget: str = "",
        offers_count: str = "",
        hire_rate: str = "",
        posted_at_text: str = "",
        category: str = "",
        score: int = 0,
        summary_ar: str = "",
        reason_ar: str = "",
        llm_provider: str = "",
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO jobs (
                    platform, external_id, url, title, snippet, description,
                    budget, offers_count, hire_rate, posted_at_text,
                    status, category, score, summary_ar, reason_ar,
                    llm_provider, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(platform, external_id) DO UPDATE SET
                    description = COALESCE(NULLIF(excluded.description, ''), jobs.description),
                    budget = COALESCE(NULLIF(excluded.budget, ''), jobs.budget),
                    offers_count = COALESCE(NULLIF(excluded.offers_count, ''), jobs.offers_count),
                    hire_rate = COALESCE(NULLIF(excluded.hire_rate, ''), jobs.hire_rate),
                    status = excluded.status,
                    category = excluded.category,
                    score = excluded.score,
                    summary_ar = excluded.summary_ar,
                    reason_ar = excluded.reason_ar,
                    llm_provider = excluded.llm_provider
                """,
                (
                    platform,
                    external_id,
                    url,
                    title,
                    snippet,
                    description,
                    budget,
                    offers_count,
                    hire_rate,
                    posted_at_text,
                    status,
                    category,
                    score,
                    summary_ar,
                    reason_ar,
                    llm_provider,
                    _utc_iso(),
                ),
            )

    def get_stats_today(self) -> dict[str, int]:
        start_of_day = _utc_now().replace(hour=0, minute=0, second=0, microsecond=0).isoformat()
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT status, COUNT(*) AS cnt
                FROM jobs
                WHERE created_at >= ?
                GROUP BY status
                """,
                (start_of_day,),
            ).fetchall()
        counts = {row["status"]: int(row["cnt"]) for row in rows}
        notified = counts.get("notified", 0)
        rejected = counts.get("rejected_prefilter", 0) + counts.get("rejected_llm", 0)
        total = sum(counts.values())
        return {
            "scanned_today": total,
            "notified_today": notified,
            "rejected_today": rejected,
        }

    def get_recent_rejected(self, limit: int = 10) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT platform, external_id, url, title, status, score,
                       category, reason_ar, created_at
                FROM jobs
                WHERE status IN ('rejected_prefilter', 'rejected_llm')
                ORDER BY id DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [dict(row) for row in rows]

    def get_recent_notified(self, limit: int = 10) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT platform, external_id, url, title, score, category,
                       summary_ar, budget, offers_count, hire_rate, created_at
                FROM jobs
                WHERE status = 'notified'
                ORDER BY id DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [dict(row) for row in rows]

    def can_send_system_alert(self, alert_key: str, cooldown_minutes: int) -> bool:
        cutoff = (_utc_now() - timedelta(minutes=cooldown_minutes)).isoformat()
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT id FROM system_alerts
                WHERE alert_key = ? AND created_at >= ?
                ORDER BY id DESC
                LIMIT 1
                """,
                (alert_key, cutoff),
            ).fetchone()
        return row is None

    def record_system_alert(self, alert_key: str, message: str) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO system_alerts (alert_key, message, created_at)
                VALUES (?, ?, ?)
                """,
                (alert_key, message, _utc_iso()),
            )
