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
![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)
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
│   ├── prometheus.yml        # scrape-конфиг
│   └── grafana/              # provisioning: datasource + дашборд
├── .github/workflows/        # CI: ruff + mypy
├── docker-compose.yml        # api + prometheus + grafana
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
