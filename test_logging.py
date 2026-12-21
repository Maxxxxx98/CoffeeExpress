"""Verify JSON logs without using a real database or a public error endpoint."""

import json
from io import StringIO

import pytest

import app as backend


@pytest.fixture
def log_output(monkeypatch):
    stream = StringIO()
    monkeypatch.setattr(backend.app.logger.handlers[0], "stream", stream)
    return stream


def read_logs(stream):
    output = stream.getvalue()
    print(output, end="")
    return [json.loads(line) for line in output.splitlines()]


def test_request_log(log_output):
    with backend.app.test_client() as client:
        response = client.get("/?token=private-marker")
    assert response.status_code == 200
    event, = read_logs(log_output)
    assert event["level"] == "INFO"
    assert event["timestamp"].endswith("+00:00")
    assert (event["method"], event["url"], event["status"]) == ("GET", "/", 200)
    assert event["client_ip"] == "127.0.0.1"
    assert "private-marker" not in str(event)


def test_database_error_log(log_output, monkeypatch):
    def unavailable():
        raise ConnectionError("private-marker")

    monkeypatch.setattr(backend, "get_db_connection", unavailable)
    with backend.app.test_client() as client:
        response = client.get("/api/products")
    assert response.status_code == 500
    error, access = read_logs(log_output)
    assert error["level"] == "ERROR"
    assert error["message"] == "Database operation failed"
    assert error["exception"] == "ConnectionError"
    assert any("fetch_menu" in line for line in error["stack_trace"])
    assert access["status"] == 500 and access["level"] == "INFO"
    assert error["url"] == access["url"] == "/api/products"
    assert "private-marker" not in str(error) + response.get_data(as_text=True)
