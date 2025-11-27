from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_normalize_endpoint_success():
    payload = {
        "product": {
            "name": "Кроссовки",
            "image_url": "http://example.com/shoes.png",
            "price": "4990.50",
            "original_price": "5990",
        }
    }
    response = client.post("/normalize", json=payload)

    assert response.status_code == 200
    data = response.json()
    assert isinstance(data, list)
    assert data[0]["title"] == "Кроссовки"
    assert data[0]["price"] == 4990.5
    assert data[0]["original_price"] == 5990.0


def test_normalize_endpoint_bad_json():
    response = client.post("/normalize", data="{broken")

    assert response.status_code == 400
    assert "Некорректный JSON" in response.json()["detail"]


def test_health():
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
