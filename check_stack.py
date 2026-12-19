"""Read-only check inside the CoffeeExpress web container."""
import json
from urllib.request import urlopen

from database import get_db_connection, postgres


def main():
    if not postgres():
        raise SystemExit("DATABASE_URL not set")
    with get_db_connection() as conn:
        rows = conn.execute("SELECT id, name, price FROM products ORDER BY id").fetchall()
        version = conn.info.server_version
    with urlopen("http://127.0.0.1:8000/api/products", timeout=5) as response:
        products = json.load(response)
    expected = [(row["id"], row["name"], row["price"]) for row in rows]
    actual = sorted((item["id"], item["name"], item["price"]) for item in products)
    if not expected or expected != actual:
        raise SystemExit("Menu mismatch or empty catalog")
    print(f"PostgreSQL {version // 10000} | GET /api/products: 200 | {len(actual)} products | OK")


if __name__ == "__main__":
    main()
