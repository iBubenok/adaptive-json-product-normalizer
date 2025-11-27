import json
from pathlib import Path

from app.normalizer import normalize_products


def _load_sample() -> dict:
    sample_path = Path(__file__).resolve().parent.parent / "Json_test_dev"
    with sample_path.open("r", encoding="utf-8") as file:
        return json.load(file)


def test_extracts_products_from_sample():
    payload = _load_sample()
    products = normalize_products(payload)

    assert products, "Должен находить хотя бы один товар в тестовом JSON"
    assert any(prod.price and prod.price > 10000 for prod in products)
    assert any(
        prod.original_price and prod.price and prod.original_price > prod.price
        for prod in products
    )


def test_handles_synonym_keys():
    payload = {
        "items": [
            {
                "product_name": "Товар 1",
                "picture": "http://example.com/1.png",
                "value": "123,45",
            }
        ]
    }
    products = normalize_products(payload)

    assert len(products) == 1
    product = products[0]
    assert product.title == "Товар 1"
    assert product.image_url == "http://example.com/1.png"
    assert product.price == 123.45


def test_supports_nested_structures():
    payload = {
        "data": {
            "nodes": [
                {
                    "label": "Гаджет",
                    "media": {"main_image": {"link": "http://example.com/g.png"}},
                    "pricing": {"current_price": {"value": "9999"}},
                }
            ]
        }
    }
    products = normalize_products(payload)

    assert len(products) == 1
    product = products[0]
    assert product.title == "Гаджет"
    assert product.image_url == "http://example.com/g.png"
    assert product.price == 9999.0


def test_generates_fallback_title_when_missing():
    payload = {"data": [{"image": "http://example.com/x.png", "price": 100}]}
    products = normalize_products(payload)

    assert products
    assert products[0].title.startswith("Неизвестный товар")
