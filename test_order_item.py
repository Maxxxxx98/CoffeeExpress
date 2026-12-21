"""Unit tests for the CoffeeExpress order item validator."""

import pytest

from app import is_valid_order_item


def test_accepts_one_serving():
    # Arrange
    item = {"name": "Лате", "quantity": 1}

    # Act
    result = is_valid_order_item(item)

    # Assert
    assert result is True


@pytest.mark.parametrize(
    "item",
    [
        pytest.param({"name": "   ", "quantity": 1}, id="blank-name"),
        pytest.param({"name": "Лате", "quantity": 0}, id="zero"),
        pytest.param({"name": "Лате", "quantity": "1"}, id="text"),
        pytest.param({"name": "Лате", "quantity": True}, id="boolean"),
    ],
)
def test_rejects_invalid_item(item):
    # Arrange: each parameter supplies one invalid item.
    # Act
    result = is_valid_order_item(item)

    # Assert
    assert result is False
