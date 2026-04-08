"""
Репозиторий для работы с постами.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import and_, not_, or_, select, update

from .config import SETTINGS
from .database import get_session, posts_table
from .logger import logger


class PostsRepository:
    """
    Репозиторий операций над таблицей posts.
    """

    @staticmethod
    async def fetch_next_candidate(excluded_ids: set[int]) -> dict[str, Any] | None:
        """
        Возвращает следующий кандидат-пост для публикации.
        """
        try:
            async with get_session() as session:
                conditions = [
                    posts_table.c.highlights_count == 0,
                    posts_table.c.channel_name == SETTINGS.source_channel_name,
                ]

                if excluded_ids:
                    conditions.append(not_(posts_table.c.id.in_(list(excluded_ids))))

                if SETTINGS.skip_posts_with_telegram_links:
                    text_is_null = posts_table.c.post_text.is_(None)
                    lower_text = posts_table.c.post_text
                    no_t_me = and_(
                        not_(lower_text.ilike("%t.me/%")),
                        not_(lower_text.ilike("%telegram.me/%")),
                        not_(lower_text.ilike("%tg://%")),
                    )
                    conditions.append(or_(text_is_null, no_t_me))

                query = (
                    select(
                        posts_table.c.id,
                        posts_table.c.channel_name,
                        posts_table.c.post_number,
                        posts_table.c.cdn_path,
                        posts_table.c.post_text,
                        posts_table.c.highlights_count,
                    )
                    .where(and_(*conditions))
                    .order_by(posts_table.c.id.desc())
                    .limit(1)
                )

                result = await session.execute(query)
                row = result.first()
                if row is None:
                    return None
                data = dict(row._mapping)
                return data
        except Exception as error:
            logger.error(f"[DB_REPO] Ошибка fetch_next_candidate: {error}")
            return None

    @staticmethod
    async def increment_highlight_count(post_id: int, increment: int = 1) -> bool:
        """
        Увеличивает highlights_count для поста.
        """
        try:
            async with get_session() as session:
                query = (
                    update(posts_table)
                    .where(posts_table.c.id == post_id)
                    .values(highlights_count=posts_table.c.highlights_count + increment)
                )
                await session.execute(query)
                await session.commit()
                return True
        except Exception as error:
            logger.error(
                f"[DB_REPO] Ошибка increment_highlight_count(post_id={post_id}): {error}"
            )
            return False
