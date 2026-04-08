"""
Точка входа универсального MAX publisher бота.
"""

from __future__ import annotations

import asyncio
import traceback

import aiomax

from .config import SETTINGS
from .database import close_database, initialize_database
from .logger import logger
from .publisher import publish_batch, resolve_target_chat_id, scheduler_loop


bot = aiomax.Bot(SETTINGS.max_bot_token, default_format="html")
_scheduler_task: asyncio.Task | None = None
_publish_lock = asyncio.Lock()


def _is_admin(user_id: int) -> bool:
    """
    Проверяет права администратора.
    """
    try:
        return user_id in SETTINGS.max_admin_ids
    except Exception:
        return False


def _admin_keyboard():
    """
    Клавиатура управления ботом.
    """
    try:
        return [
            [
                aiomax.buttons.CallbackButton("▶️ Старт авто", "admin:start_auto", intent="positive"),
                aiomax.buttons.CallbackButton("⏹ Стоп авто", "admin:stop_auto", intent="negative"),
            ],
            [aiomax.buttons.CallbackButton("📤 Опубликовать сейчас", "admin:publish_now")],
            [aiomax.buttons.CallbackButton("📊 Статус", "admin:status")],
        ]
    except Exception as error:
        logger.error(f"[MAIN] Ошибка _admin_keyboard: {error}")
        return None


async def _ensure_scheduler_started() -> bool:
    """
    Запускает планировщик, если он ещё не запущен.
    """
    global _scheduler_task
    try:
        if _scheduler_task is None or _scheduler_task.done():
            _scheduler_task = asyncio.create_task(scheduler_loop(bot, publish_lock=_publish_lock))
            logger.info("[MAIN] Планировщик запущен")
            return True
        return False
    except Exception as error:
        logger.error(f"[MAIN] Ошибка _ensure_scheduler_started: {error}")
        return False


async def _stop_scheduler() -> bool:
    """
    Останавливает планировщик.
    """
    global _scheduler_task
    try:
        if _scheduler_task is None or _scheduler_task.done():
            return False
        _scheduler_task.cancel()
        try:
            await _scheduler_task
        except asyncio.CancelledError:
            pass
        _scheduler_task = None
        logger.info("[MAIN] Планировщик остановлен")
        return True
    except Exception as error:
        logger.error(f"[MAIN] Ошибка _stop_scheduler: {error}")
        return False


def _status_text() -> str:
    """
    Возвращает текущий статус бота.
    """
    try:
        running = _scheduler_task is not None and not _scheduler_task.done()
        publishing = _publish_lock.locked()
        return (
            f"Планировщик: {'запущен' if running else 'остановлен'}\n"
            f"Публикация сейчас: {'да' if publishing else 'нет'}\n"
            f"Часы: {SETTINGS.schedule_hours}\n"
            f"Постов за запуск: {SETTINGS.posts_per_run}"
        )
    except Exception:
        return "Не удалось получить статус."


def validate_config() -> None:
    """
    Валидирует обязательные параметры конфигурации.
    """
    try:
        if not SETTINGS.max_bot_token:
            raise ValueError("MAX_BOT_TOKEN не задан")
        if SETTINGS.max_channel_id == 0 and not SETTINGS.max_channel_link:
            raise ValueError("Нужно задать MAX_CHANNEL_ID или MAX_CHANNEL_LINK")
        if not SETTINGS.database_url:
            raise ValueError("DATABASE_URL не задан")
        if not SETTINGS.s3_bucket:
            raise ValueError("S3_BUCKET не задан")
    except Exception as error:
        logger.error(f"[MAIN] Ошибка валидации конфигурации: {error}")
        raise


@bot.on_ready()
async def on_ready() -> None:
    """
    Хук aiomax: вызывается после старта polling.
    """
    try:
        await initialize_database()
        await _ensure_scheduler_started()
    except Exception as error:
        logger.error(f"[MAIN] Ошибка on_ready: {error}")


@bot.on_command(name="start")
async def start_command(ctx: aiomax.CommandContext) -> None:
    """
    Команда /start.
    """
    try:
        if _is_admin(ctx.user_id):
            await ctx.reply(
                "MAX Publisher готов к работе.\nОткрой панель кнопок ниже.",
                keyboard=_admin_keyboard(),
            )
            return
        await ctx.reply("Бот активен. Обратитесь к администратору для управления.")
    except Exception as error:
        logger.error(f"[MAIN] Ошибка start_command: {error}")


@bot.on_command(name="panel")
async def panel_command(ctx: aiomax.CommandContext) -> None:
    """
    Команда /panel.
    """
    try:
        if not _is_admin(ctx.user_id):
            await ctx.reply("Доступ запрещен.")
            return
        await ctx.reply("Панель управления:", keyboard=_admin_keyboard())
    except Exception as error:
        logger.error(f"[MAIN] Ошибка panel_command: {error}")


@bot.on_command(name="publish")
async def publish_command(ctx: aiomax.CommandContext) -> None:
    """
    Команда /publish: запустить batch вручную.
    """
    try:
        if not _is_admin(ctx.user_id):
            await ctx.reply("Доступ запрещен.")
            return
        if _publish_lock.locked():
            await ctx.reply("Публикация уже выполняется.")
            return
        await ctx.reply("Запускаю публикацию...")
        asyncio.create_task(publish_batch(bot, publish_lock=_publish_lock))
    except Exception as error:
        logger.error(f"[MAIN] Ошибка publish_command: {error}")


@bot.on_command(name="status")
async def status_command(ctx: aiomax.CommandContext) -> None:
    """
    Команда /status.
    """
    try:
        if not _is_admin(ctx.user_id):
            await ctx.reply("Доступ запрещен.")
            return
        await ctx.reply(_status_text())
    except Exception as error:
        logger.error(f"[MAIN] Ошибка status_command: {error}")


@bot.on_command(name="chats")
async def chats_command(ctx: aiomax.CommandContext) -> None:
    """
    Команда /chats: показывает доступные чаты для бота.
    """
    try:
        if not _is_admin(ctx.user_id):
            await ctx.reply("Доступ запрещен.")
            return

        chats = []
        async for chat in bot.get_chats():
            chats.append(chat)

        if not chats:
            await ctx.reply("У бота нет доступных чатов.")
            return

        lines = ["Доступные чаты:"]
        for chat in chats[:20]:
            lines.append(f"- id={chat.chat_id}, title={chat.title}, link={chat.link}")

        resolved = await resolve_target_chat_id(bot, force_refresh=True)
        lines.append("")
        lines.append(f"Выбранный chat_id: {resolved}")
        await ctx.reply("\n".join(lines))
    except Exception as error:
        logger.error(f"[MAIN] Ошибка chats_command: {error}")


@bot.on_button_callback()
async def admin_callback(callback: aiomax.Callback) -> None:
    """
    Обработчик callback-кнопок админ-панели.
    """
    try:
        if not callback.payload or not callback.payload.startswith("admin:"):
            await callback.answer(notification="Неизвестная команда")
            return

        if not _is_admin(callback.user_id):
            await callback.answer(notification="Доступ запрещен")
            return

        action = callback.payload.split(":", 1)[1]
        if action == "start_auto":
            started = await _ensure_scheduler_started()
            await callback.answer(notification="Автопубликация запущена" if started else "Уже запущена")
            return

        if action == "stop_auto":
            stopped = await _stop_scheduler()
            await callback.answer(notification="Автопубликация остановлена" if stopped else "Уже остановлена")
            return

        if action == "publish_now":
            if _publish_lock.locked():
                await callback.answer(notification="Публикация уже выполняется")
                return
            await callback.answer(notification="Запускаю публикацию...")
            asyncio.create_task(publish_batch(bot, publish_lock=_publish_lock))
            return

        if action == "status":
            await callback.answer(notification="Статус отправлен", text=_status_text(), keyboard=_admin_keyboard())
            return

        await callback.answer(notification="Неизвестное действие")
    except Exception as error:
        logger.error(f"[MAIN] Ошибка admin_callback: {error}")
        try:
            await callback.answer(notification="Ошибка выполнения")
        except Exception as cb_error:
            logger.error(f"[MAIN] Ошибка callback.answer: {cb_error}")


def main() -> None:
    """
    Запуск приложения.
    """
    try:
        validate_config()
        logger.info("[MAIN] Запуск Universal MAX Publisher...")
        bot.run()
    except KeyboardInterrupt:
        logger.info("[MAIN] Остановка по KeyboardInterrupt")
    except Exception:
        logger.error(f"[MAIN] Критическая ошибка: {traceback.format_exc()}")
    finally:
        try:
            asyncio.run(close_database())
        except Exception as error:
            logger.error(f"[MAIN] Ошибка закрытия БД: {error}")
        logger.info("[MAIN] Завершено")


if __name__ == "__main__":
    main()
