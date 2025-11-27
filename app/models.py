from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class ProductResponse(BaseModel):
    title: str
    image_url: str | None = None
    price: float | None = None
    original_price: float | None = Field(default=None)

    model_config = ConfigDict(extra="ignore")


class ErrorResponse(BaseModel):
    detail: str


class HealthResponse(BaseModel):
    status: str
