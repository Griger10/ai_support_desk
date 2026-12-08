# AI Support Desk

**AI-платформа для инженеров поддержки** — бэкенд на FastAPI с LLM-чатом, анализом обращений и документов, tool-calling, наблюдаемостью и полным Docker-стеком.

> Проект написан вручную на ~90%: архитектура, код и инфраструктура — осознанные инженерные решения, а не сгенерированный шаблон.

## Стек

![Python](https://img.shields.io/badge/Python-3.15-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.165+-009688?logo=fastapi&logoColor=white)
![uv](https://img.shields.io/badge/uv-package%20manager-DE5FE9?logo=astral&logoColor=white)
![Pydantic](https://img.shields.io/badge/Pydantic-v2-E92063?logo=pydantic&logoColor=white)
![OpenAI](https://img.shields.io/badge/OpenAI--compatible-LLM%20API-412991?logo=openai&logoColor=white)
![Prometheus](https://img.shields.io/badge/Prometheus-metrics-E6522C?logo=prometheus&logoColor=white)
![Grafana](https://img.shields.io/badge/Grafana-dashboards-F46800?logo=grafana&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-Compose%20%2B%20Swarm-2496ED?logo=docker&logoColor=white)
![Ruff](https://img.shields.io/badge/Ruff-lint-D7FF64?logo=ruff&logoColor=black)
![mypy](https://img.shields.io/badge/mypy-typecheck-2A6DB2)
![pytest](https://img.shields.io/badge/pytest-tests-0A9EDC?logo=pytest&logoColor=white)

## Основные возможности

**Чат поддержки с LLM**
- Сессии диалогов с управлением жизненным циклом (создание, снапшоты, сброс, удаление)
- Стриминг ответов через SSE (`Server-Sent Events`)
- Sliding-window история с токен-бюджетом на `tiktoken` + автоматическое саммари старой истории
- Tool-calling с ограничением шагов: статус заказа, политика возврата, оформление возврата (с подтверждением/отменой действия пользователем)

**Анализ обращений (`/support-requests/analyze`)**
- Структурированный разбор обращения: категория, номер заказа, продукт, срочность, уверенность модели, недостающие поля
- Механика «repair attempts» — повторные попытки при невалидном ответе модели

**Анализ файлов (`/files/analyze`)**
- PDF, DOCX, XLSX, CSV и изображения — с валидацией типа и размера
- Чанкинг и анализ больших документов, извлечение таблиц, анализ изображений
- Временное изолированное хранение загрузок, флаг `require_human_review`

**Инженерная обвязка**
- Версионирование промптов через реестр (v1.0.0 → v1.3.0) — можно сравнивать версии и откатываться
- Evals: прогон качества чат-промптов на тестовых кейсах с сохранением результатов
- Наблюдаемость: Prometheus-метрики LLM (вызовы, токены, длительность, стоимость), структурированные логи с `request-id`
- Оценка стоимости каждого запроса по тарифам модели (цена за миллион токенов)
- Конфигурация через `pydantic-settings` с валидацией на старте
- CLI-консоль для локальной работы с чатом и анализатором (`python -m ai_support_desk`)

## Архитектура

```
┌─────────────────────────────────────────────────────┐
│ API-слой (api/)                                     │
│ routers · schemas · middleware (request-id) · SSE   │
├─────────────────────────────────────────────────────┤
│ Сервисный слой                                      │
│ chat · conversation · history · support_request_    │
│ analyzer · files (document_ai_service)              │
├─────────────────────────────────────────────────────┤
│ Доменные интеграции                                 │
│ llm (client, limits, cost) · tools (registry,       │
│ tool_loop) · files/extractors · prompts (registry)  │
├─────────────────────────────────────────────────────┤
│ Инфраструктура                                      │
│ observability (metrics, logs) · shared/config · di  │
└─────────────────────────────────────────────────────┘
```

- **API-слой** — тонкий: валидация входа, маппинг доменных ошибок в HTTP, SSE-кодирование
- **Сервисный слой** — бизнес-логика без зависимости от HTTP
- **Доменные интеграции** — клиент LLM с семафором конкурентности и таймаутами, реестр инструментов, экстракторы файлов, версионированные промпты
- **Инфраструктура** — единый DI-контейнер (`di.py`), конфиг, метрики, логирование

## Структура репозитория

```
ai_support_desk/
├── backend/                  # FastAPI-приложение
│   ├── src/ai_support_desk/  # исходный код (src-layout)
│   ├── tests/unit/           # юнит-тесты
│   ├── tests/evals/          # evals качества промптов
│   └── Dockerfile
├── monitoring/
│   ├── prometheus.yml        # scrape-конфиг (compose)
│   ├── prometheus.swarm.yml  # scrape-конфиг (swarm, DNS SD)
│   └── grafana/              # provisioning: datasource + дашборд
├── .github/workflows/        # CI: ruff + mypy
├── docker-compose.yml        # api + prometheus + grafana
├── docker-compose.swarm.yml  # swarm-стек: 3 реплики api
└── Justfile                  # команды разработки
```

## Быстрый старт

**Требования:** Docker с Compose (или Python 3.15 + uv для локального запуска).

```bash
# 1. Создать .env в корне (минимум — ключ LLM)
echo "LLM_API_KEY=ваш_ключ" > .env

# 2. Поднять весь стек
docker compose up -d --build
```

| Сервис     | URL                          |
|------------|------------------------------|
| API + docs | http://localhost:8000/docs   |
| Метрики    | http://localhost:8000/metrics |
| Prometheus | http://localhost:9090        |
| Grafana    | http://localhost:3000 (admin/admin) |

Дашборд **«AI Support Desk — LLM»** подхватывается Grafana автоматически.

**Локальная разработка без Docker:**

```bash
cd backend
uv sync
uv run uvicorn ai_support_desk.api.entrypoint:app --reload   # API
uv run python -m ai_support_desk                             # CLI-консоль
```

## Запуск в Docker Swarm

Для отказоустойчивого запуска есть отдельный стек `docker-compose.swarm.yml`: **3 реплики API** за routing mesh, rolling update с откатом при ошибке, лимиты ресурсов, Prometheus и Grafana на manager-ноде.

```bash
docker swarm init                        # один раз на машине
just up-backend-swarm                    # сборка образа + docker stack deploy
just down-backend-swarm                  # удалить стек
```

Ключевые особенности swarm-конфигурации:

- **Prometheus + DNS service discovery** (`monitoring/prometheus.swarm.yml`): таргеты резолвятся через `tasks.ai-support-desk_api` — Docker DNS возвращает IP **всех реплик**, и каждая скрейпится отдельно. Статический таргет `api:8000` здесь не подходит: он ведёт на VIP routing mesh, и scrape попадал бы в случайную реплику. Новые реплики подхватываются автоматически при масштабировании
- **Дашборд Grafana** поддерживает реплики: переменная-фильтр «Реплика», панели «Реплик онлайн», «Доступность реплик (up)» и разбивка вызовов по `instance`
- **Rolling update**: `update_config` с `order: start-first` и `failure_action: rollback` — обновление без даунтайма, автоматический откат при неудаче
- **Обновление кода**: `just up-backend-swarm` пересобирает образ и передеплоит стек

Масштабирование:

```bash
docker service scale ai-support-desk_api=5
```

Нюансы для multi-node кластера:

- Образ `ai-support-desk:local` существует только локально — для нескольких нод запушьте его в registry и обновите `image:` в стеке
- Bind-монты `./monitoring/...` резолвятся на ноде запуска контейнера; constraint `node.role == manager` + деплой с manager-ноды закрывают этот случай, для multi-manager лучше перейти на `docker config`

Перед запуском swarm-стека остановите compose-стек (`docker compose down`) — порты 8000/9090/3000 общие.

### Распределённая блокировка сессий чата

Все реплики API используют общий Redis. Перед изменением сессии `ChatService` захватывает блокировку по её ID через `edit_session(session_id)`. Она покрывает чтение, изменение и запись истории, очистку и удаление. Операции над разными сессиями выполняются независимо. Обычный `GET` читает последнюю сохранённую версию без захвата блокировки.

- Redis хранит блокировку в ключе `chat:session:lock:{session_id}` с уникальным токеном владельца. Если ключ уже занят, запрос на изменение сессии получает `409 Conflict`. После открытия SSE-потока конфликт приходит событием `error` с кодом `chat_session_conflict`.
- Срок аренды составляет до 30 секунд и продлевается каждые 10 секунд, пока операция активна. Для ответа чата аренда ограничена оставшимся временем общего дедлайна `STREAM_TIMEOUT_SECONDS` (60 секунд по умолчанию). По истечении дедлайна SSE отправляет `chat_stream_timeout`. Если реплика остановилась, блокировка освобождается по TTL.
- Lua-скрипты проверяют токен и выполняют сохранение или удаление атомарно. Просроченный запрос не сможет перезаписать историю. Сохранение обновляет только существующий ключ сессии, поэтому запоздавший ответ не восстановит удалённую сессию.

Блокировка защищает состояние сессии в Redis, включая запись `pending_confirmation_id`. Данные подготовленного действия пока хранятся в памяти реплики, которая его создала. Для подтверждения с любой реплики им потребуется общее хранилище.

## Разработка

```bash
just backend-format   # ruff format + ruff check --fix + mypy
just backend-test     # pytest
```

CI (GitHub Actions) на каждый push/PR в `master`: линт `ruff` и типизация `mypy --no-incremental`.

## Конфигурация

Все настройки — переменные окружения (см. `backend/src/ai_support_desk/shared/config.py`):

| Переменная | По умолчанию | Описание |
|---|---|---|
| `LLM_API_KEY` | — (обязательна) | Ключ LLM-провайдера |
| `BASE_URL` | `https://api.proxyapi.ru/v1` | OpenAI-совместимый endpoint |
| `MODEL` | `gpt-4.1` | Модель |
| `TEMPERATURE` | `0.2` | Температура генерации |
| `CHAT_INPUT_TOKEN_BUDGET` | `6000` | Токен-бюджет входа чата |
| `TOOL_MAX_STEPS` | `3` | Максимум шагов tool-calling |
| `FILE_MAX_SIZE_BYTES` | `10 MiB` | Лимит загружаемого файла |
| `LLM_MAX_CONCURRENT_REQUESTS` | `4` | Семафор конкурентных вызовов LLM |
| `LLM_INPUT/OUTPUT_PRICE_PER_MILLION` | — | Тарифы для оценки стоимости |
| `LLM_COST_CURRENCY` | `RUB` | Валюта стоимости |
