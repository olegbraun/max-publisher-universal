"""
Публикация постов в MAX с фильтрами и расписанием.
"""

from __future__ import annotations

import asyncio
import datetime as dt
import html
import os
import re
import shutil
import tempfile
from typing import Iterable

import aiomax

from .config import SETTINGS
from .logger import logger
from .repository import PostsRepository
from .s3_storage import download_files_to_temp
from .watermark import add_watermark


_resolved_chat_id: int = SETTINGS.max_channel_id


def _contains_telegram_link(text: str | None) -> bool:
    """
    Проверяет наличие Telegram-ссылок в тексте.
    """
    try:
        if not text:
            return False
        return bool(
            re.search(
                r"(https?://)?(t\.me|telegram\.me)/\S+|tg://\S+",
                text,
                flags=re.IGNORECASE,
            )
        )
    except Exception as error:
        logger.error(f"[PUBLISH] Ошибка _contains_telegram_link: {error}")
        return False


def _split_long_text(text: str, max_length: int = 4000) -> list[str]:
    """
    Делит длинный текст на части <= 4000 символов.
    """
    try:
        if not text:
            return []
        if len(text) <= max_length:
            return [text]

        parts: list[str] = []
        remaining = text
        while len(remaining) > max_length:
            split_at = remaining.rfind("\n", 0, max_length)
            if split_at == -1:
                split_at = remaining.rfind(" ", 0, max_length)
            if split_at == -1:
                split_at = max_length
            chunk = remaining[:split_at].strip()
            if chunk:
                parts.append(chunk)
            remaining = remaining[split_at:].strip()
        if remaining:
            parts.append(remaining)
        return parts
    except Exception as error:
        logger.error(f"[PUBLISH] Ошибка _split_long_text: {error}")
        return [text] if text else []


def _clean_html_safely(text: str) -> str:
    """
    Fallback очистка HTML.
    """
    try:
        if not text:
            return ""
        out = html.unescape(text)
        out = re.sub(r"<[^>]*>", "", out)
        out = out.replace("\\n", "\n")
        out = re.sub(r"[ \t]+", " ", out)
        out = re.sub(r" *\n *", "\n", out)
        return out.strip()
    except Exception:
        return text or ""


def _prepare_post_text(post_text: str | None) -> str:
    """
    Подготавливает текст и добавляет footer-ссылки.
    """
    try:
        text = (post_text or "").replace("\\n", "\n")
        text = re.sub(r"Пост:\s*\d+\s*", "", text).strip()

        footer = (
            f"<a href='{SETTINGS.footer_max_url}'>{SETTINGS.footer_max_title}</a> | "
            f"<a href='{SETTINGS.footer_tg_url}'>{SETTINGS.footer_tg_title}</a> | "
            f"<a href='{SETTINGS.footer_market_url}'>{SETTINGS.footer_market_title}</a>"
        )
        return f"{text}\n\n{footer}" if text else footer
    except Exception as error:
        logger.error(f"[PUBLISH] Ошибка _prepare_post_text: {error}")
        return post_text or ""


def _categorize_post_files(temp_dir: str) -> tuple[list[str], list[str]]:
    """
    Разделяет файлы поста на изображения и дополнительные файлы.
    """
    try:
        all_files = os.listdir(temp_dir)

        image_files = [
            os.path.join(temp_dir, file_name)
            for file_name in all_files
            if file_name.lower().endswith((".jpg", ".jpeg")) and file_name.split(".")[0].isdigit()
        ]
        image_files.sort(key=lambda item: int(os.path.basename(item).split(".")[0]))

        additional_files = [
            os.path.join(temp_dir, file_name)
            for file_name in all_files
            if (
                file_name.lower().endswith(
                    (
                        ".stl", ".zip", ".3mf", ".rar", ".pdf", ".doc", ".docx", ".txt",
                        ".rtf", ".odt", ".7z", ".tar", ".gz", ".obj", ".ply"
                    )
                )
            )
        ]
        additional_files.sort()

        return image_files, additional_files
    except Exception as error:
        logger.error(f"[PUBLISH] Ошибка _categorize_post_files: {error}")
        return [], []


def _chunked(items: Iterable, size: int) -> list[list]:
    """
    Делит список на чанки.
    """
    try:
        items_list = list(items)
        return [items_list[index:index + size] for index in range(0, len(items_list), size)]
    except Exception as error:
        logger.error(f"[PUBLISH] Ошибка _chunked: {error}")
        return []


def _normalize_link(link: str | None) -> str:
    """
    Нормализует ссылку для сравнения.
    """
    try:
        if not link:
            return ""
        return link.strip().rstrip("/").lower()
    except Exception:
        return ""


async def resolve_target_chat_id(bot: aiomax.Bot, force_refresh: bool = False) -> int | None:
    """
    Определяет chat_id для публикации.
    """
    global _resolved_chat_id
    try:
        if not force_refresh and _resolved_chat_id != 0:
            return _resolved_chat_id

        chats: list[aiomax.Chat] = []
        async for chat in bot.get_chats():
            chats.append(chat)

        if not chats:
            logger.error("[PUBLISH] Бот не состоит ни в одном чате MAX")
            return None

        if SETTINGS.max_channel_id != 0:
            for chat in chats:
                if chat.chat_id == SETTINGS.max_channel_id:
                    _resolved_chat_id = chat.chat_id
                    return _resolved_chat_id

        wanted_link = _normalize_link(SETTINGS.max_channel_link)
        if wanted_link:
            for chat in chats:
                if _normalize_link(getattr(chat, "link", None)) == wanted_link:
                    _resolved_chat_id = chat.chat_id
                    return _resolved_chat_id

        if len(chats) == 1:
            _resolved_chat_id = chats[0].chat_id
            logger.warning(
                f"[PUBLISH] Автовыбор единственного доступного чата: {_resolved_chat_id}"
            )
            return _resolved_chat_id

        logger.error(
            "[PUBLISH] Не удалось определить целевой чат. Укажи корректный MAX_CHANNEL_ID. "
            + ", ".join(f"{chat.chat_id}:{chat.title}" for chat in chats)
        )
        return None
    except Exception as error:
        logger.error(f"[PUBLISH] Ошибка resolve_target_chat_id: {error}")
        return None


async def _send_message_with_retries(
    bot: aiomax.Bot,
    *,
    text: str | None = None,
    attachments: list | None = None,
    format_mode: str | None = "html",
    retries: int = 5,
) -> bool:
    """
    Отправляет сообщение в MAX с ретраями.
    """
    for attempt in range(1, retries + 1):
        try:
            target_chat_id = await resolve_target_chat_id(bot)
            if target_chat_id is None:
                return False

            await bot.send_message(
                chat_id=target_chat_id,
                text=text,
                format=format_mode,
                attachments=attachments or None,
                notify=True,
                disable_link_preview=False,
            )
            return True
        except Exception as error:
            logger.error(f"[PUBLISH] Ошибка отправки в MAX ({attempt}/{retries}): {error}")
            if attempt < retries:
                await asyncio.sleep(2)
            else:
                return False
    return False


async def _upload_images(bot: aiomax.Bot, image_paths: list[str]) -> list:
    """
    Загружает изображения в MAX после watermark.
    """
    attachments: list = []
    try:
        with tempfile.TemporaryDirectory(prefix="maxpub_wm_") as wm_dir:
            for image_path in image_paths:
                try:
                    filename = os.path.basename(image_path)
                    copy_path = os.path.join(wm_dir, filename)
                    shutil.copy(image_path, copy_path)
                    add_watermark(copy_path, SETTINGS.max_watermark_text)
                    attachment = await bot.upload_image(copy_path)
                    attachments.append(attachment)
                except Exception as image_error:
                    logger.error(f"[PUBLISH] Ошибка обработки изображения {image_path}: {image_error}")
        return attachments
    except Exception as error:
        logger.error(f"[PUBLISH] Ошибка _upload_images: {error}")
        return attachments


async def _upload_files(bot: aiomax.Bot, file_paths: list[str]) -> list:
    """
    Загружает дополнительные файлы в MAX.
    """
    attachments: list = []
    try:
        for file_path in file_paths:
            try:
                attachment = await bot.upload_file(file_path)
                attachments.append(attachment)
            except Exception as file_error:
                logger.error(f"[PUBLISH] Ошибка upload файла {file_path}: {file_error}")
        return attachments
    except Exception as error:
        logger.error(f"[PUBLISH] Ошибка _upload_files: {error}")
        return attachments


async def _send_post_to_max(bot: aiomax.Bot, post: dict) -> tuple[bool, bool]:
    """
    Отправляет пост в MAX.

    Returns:
        tuple[bool, bool]:
            (успешно_опубликован, пост_нужно_пометить_как_пропущенный)
    """
    temp_dir: str | None = None
    try:
        if SETTINGS.skip_posts_with_telegram_links and _contains_telegram_link(post.get("post_text")):
            logger.info(f"[PUBLISH] Пропуск поста #{post.get('post_number')}: найден TG линк")
            return False, True

        temp_dir = await download_files_to_temp(post["cdn_path"])
        image_files, additional_files = _categorize_post_files(temp_dir)

        if SETTINGS.require_additional_files and not additional_files:
            logger.info(f"[PUBLISH] Пропуск поста #{post.get('post_number')}: нет дополнительных файлов")
            return False, True

        prepared_text = _prepare_post_text(post.get("post_text"))
        text_parts = _split_long_text(prepared_text)
        sent_anything = False

        if image_files:
            image_attachments = await _upload_images(bot, image_files)
            if image_attachments:
                chunks = _chunked(image_attachments, 10)
                first_text = text_parts[0] if text_parts else None
                for index, chunk in enumerate(chunks):
                    ok = await _send_message_with_retries(
                        bot,
                        text=first_text if index == 0 else None,
                        attachments=chunk,
                        format_mode="html" if index == 0 else None,
                    )
                    sent_anything = sent_anything or ok

        if text_parts and len(text_parts) > 1:
            for part in text_parts[1:]:
                ok = await _send_message_with_retries(bot, text=part, format_mode="html")
                sent_anything = sent_anything or ok
                if not ok:
                    fallback = _clean_html_safely(part)
                    ok_plain = await _send_message_with_retries(bot, text=fallback, format_mode=None)
                    sent_anything = sent_anything or ok_plain

        if additional_files:
            file_attachments = await _upload_files(bot, additional_files)
            for chunk in _chunked(file_attachments, 10):
                ok = await _send_message_with_retries(bot, attachments=chunk, format_mode=None)
                sent_anything = sent_anything or ok

        if not image_files and not additional_files and prepared_text:
            ok = await _send_message_with_retries(bot, text=prepared_text, format_mode="html")
            sent_anything = sent_anything or ok

        if sent_anything:
            return True, False
        return False, False
    except Exception as error:
        logger.error(f"[PUBLISH] Ошибка _send_post_to_max: {error}")
        return False, False
    finally:
        try:
            if temp_dir and os.path.exists(temp_dir):
                shutil.rmtree(temp_dir, ignore_errors=True)
        except Exception as cleanup_error:
            logger.error(f"[PUBLISH] Ошибка очистки temp_dir={temp_dir}: {cleanup_error}")


async def publish_single_post(bot: aiomax.Bot, excluded_ids: set[int]) -> tuple[bool, bool]:
    """
    Публикует один валидный пост.

    Returns:
        tuple[bool, bool]:
            (успешно_опубликован, пост_был_проверен)
    """
    post = None
    try:
        post = await PostsRepository.fetch_next_candidate(excluded_ids)
        if not post:
            logger.warning("[PUBLISH] Нет доступных постов-кандидатов")
            return False, False

        excluded_ids.add(int(post["id"]))

        logger.info(
            f"[PUBLISH] Проверка поста #{post['post_number']} "
            f"(id={post['id']}, source={post['channel_name']})"
        )

        published, should_mark_skipped = await _send_post_to_max(bot, post)
        if published:
            await PostsRepository.increment_highlight_count(int(post["id"]), increment=1)
            logger.info(f"[PUBLISH] Пост #{post['post_number']} опубликован")
            return True, True

        if should_mark_skipped and SETTINGS.mark_skipped_posts_as_processed:
            await PostsRepository.increment_highlight_count(int(post["id"]), increment=1)
            logger.info(f"[PUBLISH] Пост #{post['post_number']} помечен как пропущенный")

        logger.warning(f"[PUBLISH] Пост #{post['post_number']} не опубликован")
        return False, True
    except Exception as error:
        logger.error(f"[PUBLISH] Ошибка publish_single_post: {error}")
        return False, post is not None


async def publish_batch(bot: aiomax.Bot, publish_lock: asyncio.Lock | None = None) -> None:
    """
    Публикует POSTS_PER_RUN валидных постов (ищет дальше при пропусках).
    """
    try:
        async def _run_batch():
            published_count = 0
            checked_count = 0
            excluded_ids: set[int] = set()

            logger.info(
                f"[PUBLISH] Старт batch: нужно {SETTINGS.posts_per_run}, "
                f"лимит проверки {SETTINGS.max_publish_search_limit}"
            )

            while (
                published_count < SETTINGS.posts_per_run
                and checked_count < SETTINGS.max_publish_search_limit
            ):
                published, had_candidate = await publish_single_post(bot, excluded_ids)
                if not had_candidate:
                    break

                checked_count += 1
                if published:
                    published_count += 1
                    if published_count < SETTINGS.posts_per_run:
                        await asyncio.sleep(SETTINGS.delay_between_posts_seconds)
                else:
                    await asyncio.sleep(1)

            if published_count < SETTINGS.posts_per_run:
                logger.warning(
                    f"[PUBLISH] Опубликовано {published_count}/{SETTINGS.posts_per_run}. "
                    f"Проверено: {checked_count}/{SETTINGS.max_publish_search_limit}"
                )
            else:
                logger.info(
                    f"[PUBLISH] Готово: {published_count}/{SETTINGS.posts_per_run}. "
                    f"Проверено: {checked_count}"
                )

        if publish_lock is None:
            await _run_batch()
        else:
            async with publish_lock:
                await _run_batch()
    except Exception as error:
        logger.error(f"[PUBLISH] Ошибка publish_batch: {error}")


async def scheduler_loop(bot: aiomax.Bot, publish_lock: asyncio.Lock | None = None) -> None:
    """
    Запускает публикацию по расписанию.
    """
    published_hours: set[int] = set()
    last_day = dt.datetime.now().day
    logger.info(
        f"[SCHEDULER] Запущен. Часы: {SETTINGS.schedule_hours}, "
        f"постов за запуск: {SETTINGS.posts_per_run}"
    )

    while True:
        try:
            now = dt.datetime.now()
            if now.day != last_day:
                published_hours.clear()
                last_day = now.day
                logger.info("[SCHEDULER] Новый день, трекер часов очищен")

            if (
                now.hour in SETTINGS.schedule_hours
                and now.hour not in published_hours
                and now.minute == 0
            ):
                logger.info(f"[SCHEDULER] Публикация в {now.hour}:00")
                await publish_batch(bot, publish_lock=publish_lock)
                published_hours.add(now.hour)
                await asyncio.sleep(61)
            else:
                await asyncio.sleep(30)
        except asyncio.CancelledError:
            logger.info("[SCHEDULER] Остановлен")
            raise
        except Exception as error:
            logger.error(f"[SCHEDULER] Ошибка цикла: {error}")
            await asyncio.sleep(60)
