"""
Подключение к БД и модель таблицы posts (универсально для разных СУБД).
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import AsyncIterator

from sqlalchemy import Column, Integer, MetaData, Table, Text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from .config import SETTINGS
from .logger import logger


metadata = MetaData()

posts_table = Table(
    SETTINGS.posts_table_name,
    metadata,
    Column("id", Integer, primary_key=True),
    Column("channel_name", Text, nullable=False),
    Column("post_number", Integer, nullable=False),
    Column("cdn_path", Text, nullable=False),
    Column("post_text", Text, nullable=True),
    Column("highlights_count", Integer, nullable=False, default=0),
    Column("creation_date", Text, nullable=False),
)


def create_engine_and_sessionmaker():
    """
    Создаёт async engine и фабрику сессий SQLAlchemy.
    """
    try:
        engine = create_async_engine(
            SETTINGS.database_url,
            pool_pre_ping=True,
            future=True,
        )
        session_factory = async_sessionmaker(
            bind=engine,
            expire_on_commit=False,
            class_=AsyncSession,
        )
        return engine, session_factory
    except Exception as error:
        logger.error(f"[DB] Ошибка create_engine_and_sessionmaker: {error}")
        raise


engine, session_factory = create_engine_and_sessionmaker()


async def initialize_database() -> None:
    """
    Создаёт таблицу posts при отсутствии.
    """
    try:
        async with engine.begin() as connection:
            await connection.run_sync(metadata.create_all)
        logger.info(f"[DB] Таблица '{SETTINGS.posts_table_name}' проверена/создана")
    except Exception as error:
        logger.error(f"[DB] Ошибка initialize_database: {error}")
        raise


@asynccontextmanager
async def get_session() -> AsyncIterator[AsyncSession]:
    """
    Контекстный менеджер для async-сессии БД.
    """
    session: AsyncSession | None = None
    try:
        session = session_factory()
        yield session
    except Exception as error:
        logger.error(f"[DB] Ошибка get_session: {error}")
        raise
    finally:
        try:
            if session is not None:
                await session.close()
        except Exception as close_error:
            logger.error(f"[DB] Ошибка закрытия сессии: {close_error}")


async def close_database() -> None:
    """
    Закрывает engine базы данных.
    """
    try:
        await engine.dispose()
        logger.info("[DB] Engine закрыт")
    except Exception as error:
        logger.error(f"[DB] Ошибка close_database: {error}")
