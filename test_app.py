"""Integration tests for CoffeeExpress using a separate SQLite file per test."""

from http import HTTPStatus

import pytest

import database
from werkzeug.security import generate_password_hash
from app import app

ADMIN_CREDENTIALS = {"username": "admin", "password": "test-only"}
TEST_HASH = generate_password_hash(ADMIN_CREDENTIALS["password"]).encode().hex()


@pytest.fixture(name="client")
def make_client(tmp_path, monkeypatch):
    """Redirect all connections before creating the schema or serving requests."""
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setitem(app.config, "ADMIN_HASH_HEX", TEST_HASH)
    monkeypatch.setattr(database, "DB_DIR", str(tmp_path))
    monkeypatch.setattr(database, "DB_PATH", str(tmp_path / "test.db"))
    monkeypatch.setitem(app.config, "TESTING", True)
    monkeypatch.setitem(app.config, "SECRET_KEY", "test-only")
    database.init_db()
    with app.test_client() as test_client:
        yield test_client


@pytest.fixture(name="order")
def make_order():
    """Build a fresh order with two drinks and optional extras."""
    return {
        "customer_name": "Максим Тестовий",
        "customer_phone": "+380671112233",
        "pickup_time": "через 20 хвилин",
        "items": [{
            "id": 1,
            "name": "Капучино",
            "details": "Розмір: M, Молоко: Вівсяне, Сироп: Карамель",
            "price": 95.0,
            "quantity": 2,
        }],
        "total_price": 190.0,
    }


def login(client):
    """Start an authenticated session."""
    response = client.post("/api/auth/login", json=ADMIN_CREDENTIALS)
    assert response.status_code == HTTPStatus.OK


def create_order(client, order):
    """Create an order and return its assigned ID."""
    response = client.post("/api/orders", json=order)
    assert response.status_code == HTTPStatus.CREATED
    assert response.json["status"] == "Нове"
    return response.json["order_id"]


def get_orders(client):
    """Read the saved orders through the staff API."""
    response = client.get("/api/orders")
    assert response.status_code == HTTPStatus.OK
    return response.json


def test_fetch_products_catalog(client):
    """The seeded catalog contains products with a name and price."""
    response = client.get("/api/products")
    assert response.status_code == HTTPStatus.OK
    products = response.json
    assert isinstance(products, list) and products
    assert all(product["name"] and product["price"] > 0 for product in products)


def test_create_order_success(client, order):
    """Verify that the journal contains the submitted order."""
    order_id = create_order(client, order)
    login(client)
    saved, = get_orders(client)
    assert saved["id"] == order_id
    assert saved["items"] == order["items"]
    assert saved["total_price"] == order["total_price"]
    assert saved["status"] == "Нове"


def test_create_order_invalid_phone(client, order):
    """Reject a malformed phone number without saving the order."""
    order["customer_phone"] = "invalid-number-123"
    response = client.post("/api/orders", json=order)
    assert response.status_code == HTTPStatus.BAD_REQUEST
    assert "error" in response.json
    login(client)
    assert get_orders(client) == []


def test_create_order_empty_cart(client, order):
    """An empty cart must not produce a journal entry."""
    order["items"] = []
    response = client.post("/api/orders", json=order)
    assert response.status_code == HTTPStatus.BAD_REQUEST
    login(client)
    assert get_orders(client) == []


def test_admin_orders_unauthorized_access(client):
    """Guests cannot read the journal."""
    response = client.get("/api/orders")
    assert response.status_code == HTTPStatus.UNAUTHORIZED
    assert "error" in response.json


def test_admin_authentication_and_status_update(client, order):
    """Require a successful update and verify persistence in a separate request."""
    order_id = create_order(client, order)
    login(client)
    response = client.patch(f"/api/orders/{order_id}/status", json={"status": "Готується"})
    assert response.status_code == HTTPStatus.OK
    assert response.json["new_status"] == "Готується"
    saved, = get_orders(client)
    assert saved["id"] == order_id
    assert saved["status"] == "Готується"


def test_missing_order(client):
    """An empty database has no order with ID 1."""
    login(client)
    assert get_orders(client) == []
    response = client.patch("/api/orders/1/status", json={"status": "Готується"})
    assert response.status_code == HTTPStatus.NOT_FOUND


@pytest.mark.parametrize("authenticated,status,expected", [
    (False, "Готується", HTTPStatus.UNAUTHORIZED),
    (True, "Невідомий", HTTPStatus.BAD_REQUEST),
])
def test_rejected_update(client, order, authenticated, status, expected):
    """Rejected requests must leave the original status intact."""
    order_id = create_order(client, order)
    if authenticated:
        login(client)
    response = client.patch(f"/api/orders/{order_id}/status", json={"status": status})
    assert response.status_code == expected
    if not authenticated:
        login(client)
    saved, = get_orders(client)
    assert saved["status"] == "Нове"


def test_invalid_login(client):
    """An incorrect password cannot start a staff session."""
    credentials = dict(ADMIN_CREDENTIALS, password="wrong-password")
    response = client.post("/api/auth/login", json=credentials)
    assert response.status_code == HTTPStatus.UNAUTHORIZED
    assert client.get("/api/auth/status").json["is_authenticated"] is False


def test_logout(client):
    """Logging out revokes access to the journal."""
    login(client)
    assert client.get("/api/auth/status").json["is_authenticated"] is True
    assert client.post("/api/auth/logout").status_code == HTTPStatus.OK
    assert client.get("/api/auth/status").json["is_authenticated"] is False
    assert client.get("/api/orders").status_code == HTTPStatus.UNAUTHORIZED


@pytest.mark.parametrize("quantity", [0, -1, 1.5, "two", None, True, "2"])
def test_invalid_quantity(client, order, quantity):
    """Reject invalid quantities even when the first cart item is valid."""
    second_item = dict(order["items"][0], quantity=quantity)
    order["items"].append(second_item)
    response = client.post("/api/orders", json=order)
    assert response.status_code == HTTPStatus.BAD_REQUEST
    assert "error" in response.json
    login(client)
    assert get_orders(client) == []
