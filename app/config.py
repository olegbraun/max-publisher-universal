"""
Конфигурация универсального MAX publisher бота.
"""

from __future__ import annotations

from dataclasses import dataclass
from os import getenv

from dotenv import load_dotenv

load_dotenv()


def _parse_bool(raw: str, default: bool) -> bool:
    """
    Безопасно парсит bool из строки.
    """
    try:
        value = (raw or "").strip().lower()
        if value in {"1", "true", "yes", "y", "on"}:
            return True
        if value in {"0", "false", "no", "n", "off"}:
            return False
        return default
    except Exception:
        return default


def _parse_int(raw: str, default: int) -> int:
    """
    Безопасно парсит int.
    """
    try:
        clean = (raw or "").strip().strip('"').strip("'")
        return int(clean)
    except Exception:
        return default


def _parse_int_list(raw: str) -> list[int]:
    """
    Парсит список int из строки "1,2,3".
    """
    try:
        values: list[int] = []
        for part in (raw or "").split(","):
            cleaned = part.strip().strip('"').strip("'")
            if not cleaned:
                continue
            values.append(int(cleaned))
        return values
    except Exception:
        return []


def _parse_hours(raw: str) -> list[int]:
    """
    Парсит часы публикации.
    """
    try:
        hours: list[int] = []
        for part in (raw or "").split(","):
            cleaned = part.strip()
            if not cleaned:
                continue
            hour = int(cleaned)
            if 0 <= hour <= 23:
                hours.append(hour)
        unique = sorted(set(hours))
        return unique if unique else [9, 15, 21]
    except Exception:
        return [9, 15, 21]


@dataclass(frozen=True)
class Settings:
    """
    Runtime settings loaded from environment.
    """

    # MAX
    max_bot_token: str
    max_channel_id: int
    max_admin_ids: list[int]
    max_channel_link: str
    max_watermark_text: str

    # Source in DB
    source_channel_name: str

    # Schedule
    schedule_hours: list[int]
    posts_per_run: int
    delay_between_posts_seconds: int
    max_publish_search_limit: int

    # Filters
    skip_posts_with_telegram_links: bool
    require_additional_files: bool
    mark_skipped_posts_as_processed: bool

    # Footer
    footer_max_title: str
    footer_max_url: str
    footer_tg_title: str
    footer_tg_url: str
    footer_market_title: str
    footer_market_url: str

    # DB
    database_url: str
    posts_table_name: str

    # S3
    s3_endpoint_url: str
    s3_region: str
    s3_access_key: str
    s3_secret_key: str
    s3_bucket: str

    # Logs
    log_level: str


def load_settings() -> Settings:
    """
    Загружает настройки из переменных окружения.
    """
    try:
        settings = Settings(
            # MAX
            max_bot_token=getenv("MAX_BOT_TOKEN", "").strip(),
            max_channel_id=_parse_int(getenv("MAX_CHANNEL_ID", "0"), 0),
            max_admin_ids=_parse_int_list(getenv("MAX_ADMIN_IDS", "")),
            max_channel_link=getenv("MAX_CHANNEL_LINK", "https://max.ru/ModelForgeHub").strip(),
            max_watermark_text=getenv("MAX_WATERMARK_TEXT", "https://max.ru/ModelForgeHub").strip(),
            # Source
            source_channel_name=getenv("SOURCE_CHANNEL_NAME", "Source_Model_Channel_A").strip(),
            # Schedule
            schedule_hours=_parse_hours(getenv("SCHEDULE_HOURS", "9,15,21")),
            posts_per_run=max(1, _parse_int(getenv("POSTS_PER_RUN", "3"), 3)),
            delay_between_posts_seconds=max(
                0, _parse_int(getenv("DELAY_BETWEEN_POSTS_SECONDS", "10"), 10)
            ),
            max_publish_search_limit=max(
                1, _parse_int(getenv("MAX_PUBLISH_SEARCH_LIMIT", "200"), 200)
            ),
            # Filters
            skip_posts_with_telegram_links=_parse_bool(
                getenv("SKIP_POSTS_WITH_TELEGRAM_LINKS", "true"), True
            ),
            require_additional_files=_parse_bool(
                getenv("REQUIRE_ADDITIONAL_FILES", "true"), True
            ),
            mark_skipped_posts_as_processed=_parse_bool(
                getenv("MARK_SKIPPED_POSTS_AS_PROCESSED", "true"), True
            ),
            # Footer
            footer_max_title=getenv("FOOTER_MAX_TITLE", "Model Forge Hub").strip(),
            footer_max_url=getenv("FOOTER_MAX_URL", "https://max.ru/ModelForgeHub").strip(),
            footer_tg_title=getenv("FOOTER_TG_TITLE", "Наш Telegram").strip(),
            footer_tg_url=getenv("FOOTER_TG_URL", "https://t.me/model_forge_hub").strip(),
            footer_market_title=getenv("FOOTER_MARKET_TITLE", "Market Space").strip(),
            footer_market_url=getenv("FOOTER_MARKET_URL", "https://t.me/model_market_space").strip(),
            # DB
            database_url=getenv("DATABASE_URL", "").strip(),
            posts_table_name=getenv("POSTS_TABLE_NAME", "posts").strip(),
            # S3
            s3_endpoint_url=getenv("S3_ENDPOINT_URL", "").strip(),
            s3_region=getenv("S3_REGION", "ru-central1").strip(),
            s3_access_key=getenv("S3_ACCESS_KEY", "").strip(),
            s3_secret_key=getenv("S3_SECRET_KEY", "").strip(),
            s3_bucket=getenv("S3_BUCKET", "").strip(),
            # Logs
            log_level=getenv("LOG_LEVEL", "INFO").strip().upper(),
        )
        return settings
    except Exception as error:
        raise RuntimeError(f"Ошибка загрузки настроек: {error}") from error


SETTINGS = load_settings()
