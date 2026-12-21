"""CoffeeExpress: read-only scenario for the local Docker Compose stack."""

from locust import HttpUser, between, task
from locust.exception import StopUser

LOCAL = "http://127.0.0.1:5000"


class CoffeeVisitor(HttpUser):
    host = LOCAL
    wait_time = between(1, 3)

    def on_start(self):
        if self.host.rstrip("/") != LOCAL:
            raise StopUser()
        self.client.trust_env = False

    @task
    def browse_menu(self):
        with self.client.get(
            LOCAL + "/", name="/", timeout=10, allow_redirects=False,
            catch_response=True,
        ) as page:
            if page.status_code == 200 and "CoffeeExpress" not in page.text:
                page.failure("Storefront missing")
            elif 300 <= page.status_code < 400:
                page.failure("Unexpected redirect")

        with self.client.get(
            LOCAL + "/api/products", name="/api/products", timeout=10,
            allow_redirects=False, catch_response=True,
        ) as menu:
            if menu.status_code == 200:
                try:
                    products = menu.json()
                except ValueError:
                    menu.failure("Invalid JSON")
                    return
                if not isinstance(products, list) or not products:
                    menu.failure("Expected a non-empty product list")
            elif 300 <= menu.status_code < 400:
                menu.failure("Unexpected redirect")
