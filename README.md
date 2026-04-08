# Universal MAX Publisher

Готовый отдельный проект для автопубликации постов из вашей БД/хранилища в канал MAX.

Проект **не зависит** от текущего `PosterXpertBot` и создан как самостоятельный бот для использования другими людьми.

## Что умеет

- Публикует посты в MAX по расписанию (по умолчанию `09:00`, `15:00`, `21:00`)
- Публикует за запуск несколько постов (по умолчанию `3`)
- Берёт медиа из S3 по `cdn_path`
- Добавляет водяную марку на изображения
- Добавляет footer-ссылки в текст
- Поддерживает фильтры:
  - пропуск постов с Telegram-ссылками
  - публикация только постов с файловыми вложениями
- Ищет дальше по БД, пока не найдёт нужное количество валидных постов за запуск
- Имеет админ-команды в MAX (`/start`, `/panel`, `/publish`, `/status`, `/chats`)

## Поддержка разных БД

Поддерживается любая БД, для которой есть async driver через SQLAlchemy:

- PostgreSQL (`postgresql+asyncpg://...`)
- SQLite (`sqlite+aiosqlite:///...`)
- MySQL (`mysql+aiomysql://...`)

Вы просто меняете `DATABASE_URL` в `.env`.

## Структура

```text
max-publisher-universal/
├── app/
│   ├── main.py
│   ├── config.py
│   ├── logger.py
│   ├── database.py
│   ├── repository.py
│   ├── s3_storage.py
│   ├── watermark.py
│   └── publisher.py
├── env.example
├── requirements.txt
├── Dockerfile
└── docker-compose.example.yml
```

## Требования к таблице posts

Бот ожидает таблицу (по умолчанию `posts`) с полями:

- `id` (int, PK)
- `channel_name` (text)
- `post_number` (int)
- `cdn_path` (text) — префикс в S3, например `cdn/Channel/123`
- `post_text` (text, nullable)
- `highlights_count` (int)
- `creation_date` (text)

Если таблицы нет — бот создаст её автоматически.

## Быстрый старт (локально)

```bash
cd max-publisher-universal
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp env.example .env
```

Заполните `.env`, затем:

```bash
python -m app.main
```

## Быстрый старт (Docker)

```bash
cd max-publisher-universal
cp env.example .env
mkdir -p logs
docker compose -f docker-compose.example.yml up -d --build
docker compose -f docker-compose.example.yml logs -f
```

## Настройка .env

Минимально обязательные поля:

- `MAX_BOT_TOKEN`
- `MAX_CHANNEL_ID` (может быть отрицательным) **или** `MAX_CHANNEL_LINK`
- `DATABASE_URL`
- `S3_ENDPOINT_URL`, `S3_ACCESS_KEY`, `S3_SECRET_KEY`, `S3_BUCKET`
- `SOURCE_CHANNEL_NAME`

Пример для PostgreSQL:

```env
DATABASE_URL=postgresql+asyncpg://user:password@host:5432/dbname
```

Пример для SQLite:

```env
DATABASE_URL=sqlite+aiosqlite:///./data/posts.db
```

Пример для MySQL:

```env
DATABASE_URL=mysql+aiomysql://user:password@host:3306/dbname
```

## Настройка публикации

- `SCHEDULE_HOURS=9,15,21` — часы запуска
- `POSTS_PER_RUN=3` — сколько постов нужно опубликовать за один запуск
- `MAX_PUBLISH_SEARCH_LIMIT=200` — сколько максимум постов проверять за один запуск
- `SKIP_POSTS_WITH_TELEGRAM_LINKS=true`
- `REQUIRE_ADDITIONAL_FILES=true`
- `MARK_SKIPPED_POSTS_AS_PROCESSED=true`

## Админ-команды в MAX

Доступ для пользователей из `MAX_ADMIN_IDS`:

- `/start` — стартовое сообщение
- `/panel` — кнопки управления
- `/publish` — ручной запуск batch
- `/status` — статус планировщика
- `/chats` — список доступных боту чатов и выбранный `chat_id`

## Важно

- Бот не меняет вашу схему текущего проекта `PosterXpertBot`.
- Это отдельный проект в отдельной папке.
- Если бот не может писать в канал MAX, проверьте:
  - что бот добавлен в канал;
  - что у него есть права на публикацию;
  - корректность `MAX_CHANNEL_ID`/`MAX_CHANNEL_LINK`.
