# Adaptive JSON Product Normalizer

Сервис нормализует сырые JSON-выпуски витрин магазинов в унифицированный список товаров.

## Возможности
- HTTP API на FastAPI (`POST /normalize`, `GET /health`).
- Рекурсивный обход произвольного JSON, устойчивый к изменению вложенности и названию полей (синонимы, camelCase/snake_case/kebab-case).
- Эвристики поиска товаров в списках и вложенных объектах, попытка декодировать JSON-строки внутри полей.
- Парсинг цен из строк с валютой/разделителями, поддержка `original_price` как опционального поля.
- Логирование в stdout/stderr, Docker-образ на базе `python:3.11-slim`.

Предполагаемый репозиторий: `https://github.com/iBubenok/adaptive-json-product-normalizer`

Автор: **Yan Bubenok** (`yan@bubenok.com`, `@iBubenok`).

## Формат ответа
`POST /normalize` возвращает список объектов:
- `title` — строка, обязательна; если не найдено, генерируется `Неизвестный товар <n>`.
- `image_url` — строка или `null`.
- `price` — число или `null` (если не удалось определить цену).
- `original_price` — число; отсутствует в ответе, если исходного значения не было.

## Быстрый старт (локально)
```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Тесты:
```bash
. .venv/bin/activate
pytest
```

## Docker
Сборка и запуск:
```bash
docker build -t adaptive-json-product-normalizer .
docker run --rm -p 8000:8000 adaptive-json-product-normalizer
```

Тесты в контейнере (быстрая проверка):
```bash
docker run --rm adaptive-json-product-normalizer pytest
```

## Пример запроса/ответа
```bash
curl -X POST http://localhost:8000/normalize \
  -H "Content-Type: application/json" \
  -d @Json_test_dev
```

Фрагмент ответа:
```json
[
  {
    "title": "Apple Смартфон iPhone 15 Blue, айфон 15, nano SIM + eSIM сим-карты, без RuStore 6/128 ГБ, синий",
    "image_url": "https://ir.ozone.ru/s3/multimedia-f/6759410235.jpg",
    "price": 55137.0,
    "original_price": 300000.0
  }
]
```

## Архитектура вкратце
- `app/normalizer.py` — ядро эвристик: нормализация ключей, синонимы, поиск товаров по спискам и вложенным объектам, разбор цен, дедупликация.
- `app/main.py` — инициализация FastAPI, ручки `/normalize` и `/health`, логирование.
- `tests/` — pytest для нормализатора (включая мутации структуры) и API.
- `Json_test_dev` — исходный тестовый JSON из задания.

Детали по алгоритму и решениям см. в `DECISIONS.md`.
