from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
DB_PATH = DATA_DIR / "jobs.db"
LOG_PATH = DATA_DIR / "agent.log"


def _load_env() -> None:
    env_file = PROJECT_ROOT / ".env"
    if env_file.exists():
        load_dotenv(env_file, override=False)


@dataclass(frozen=True)
class Settings:
    host: str
    port: int
    gemini_api_key: str
    gemini_model: str
    groq_api_key: str
    groq_model: str
    telegram_bot_token: str
    telegram_chat_id: str
    min_score: int
    alert_cooldown_minutes: int
    db_path: Path

    @property
    def has_gemini(self) -> bool:
        return bool(self.gemini_api_key.strip())

    @property
    def has_groq(self) -> bool:
        return bool(self.groq_api_key.strip())

    @property
    def is_telegram_configured(self) -> bool:
        return bool(self.telegram_bot_token.strip() and self.telegram_chat_id.strip())


def get_settings(db_path: Path | None = None) -> Settings:
    _load_env()
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    return Settings(
        host=os.getenv("HOST", "127.0.0.1"),
        port=int(os.getenv("PORT", "8765")),
        gemini_api_key=os.getenv("GEMINI_API_KEY", "").strip(),
        gemini_model=os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip(),
        groq_api_key=os.getenv("GROQ_API_KEY", "").strip(),
        groq_model=os.getenv("GROQ_MODEL", "openai/gpt-oss-120b").strip(),
        telegram_bot_token=os.getenv("TELEGRAM_BOT_TOKEN", "").strip(),
        telegram_chat_id=os.getenv("TELEGRAM_CHAT_ID", "").strip(),
        min_score=int(os.getenv("MIN_SCORE", "6")),
        alert_cooldown_minutes=int(os.getenv("ALERT_COOLDOWN_MINUTES", "30")),
        db_path=db_path or DB_PATH,
    )
