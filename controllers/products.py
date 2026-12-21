from urllib.parse import quote


class ProductsController:
    """Fruit Shop v2 product endpoints."""

    def __init__(self, client):
        self.client = client

    @staticmethod
    def _item_path(product_id):
        return f"/products/{quote(str(product_id), safe='')}"

    def list(self, **params):
        return self.client.request("GET", "/products", params=params)

    def create(self, payload):
        return self.client.request("POST", "/products", json=payload)

    def get(self, product_id):
        return self.client.request("GET", self._item_path(product_id))

    def patch(self, product_id, payload):
        return self.client.request("PATCH", self._item_path(product_id), json=payload)

    def replace(self, product_id, payload):
        return self.client.request("PUT", self._item_path(product_id), json=payload)

    def put_photo(self, product_id, photo, **kwargs):
        return self.client.request(
            "PUT",
            self._item_path(product_id) + "/image",
            files={"file": ("photo.png", photo, "image/png")},
            **kwargs,
        )

    def get_photo(self, product_id):
        return self.client.request("GET", self._item_path(product_id) + "/image")

    def delete(self, product_id):
        product_id = quote(str(product_id), safe="")
        return self.client.request("DELETE", f"/products/{product_id}")
