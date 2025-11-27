from __future__ import annotations

import json
import logging
from json import JSONDecodeError

from fastapi import FastAPI, HTTPException, Request

from .logging_config import setup_logging
from .models import ErrorResponse, HealthResponse, ProductResponse
from .normalizer import normalize_products

setup_logging()
logger = logging.getLogger(__name__)

app = FastAPI(
    title="JSON Product Normalizer",
    description="Сервис нормализации JSON от витрины магазина в список товаров.",
    version="1.0.0",
)


@app.post(
    "/normalize",
    response_model=list[ProductResponse],
    response_model_exclude_unset=True,
    responses={400: {"model": ErrorResponse}},
)
async def normalize(request: Request) -> list[ProductResponse]:
    try:
        raw_body = await request.body()
    except Exception as exc:  # pragma: no cover - для защиты от неожиданных ошибок чтения тела
        logger.warning("Не удалось прочитать тело запроса: %s", exc)
        raise HTTPException(status_code=400, detail="Не удалось прочитать тело запроса")

    if not raw_body:
        raise HTTPException(status_code=400, detail="Пустое тело запроса")

    try:
        payload = json.loads(raw_body)
    except JSONDecodeError:
        logger.info("Некорректный JSON получен от клиента")
        raise HTTPException(status_code=400, detail="Некорректный JSON: не удалось разобрать тело")

    products = normalize_products(payload)
    response_payload = [
        ProductResponse(
            title=product.title,
            image_url=product.image_url,
            price=product.price,
            **(
                {"original_price": product.original_price}
                if product.original_price is not None
                else {}
            ),
        )
        for product in products
    ]
    return response_payload


@app.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    return HealthResponse(status="ok")


def get_app() -> FastAPI:
    return app
