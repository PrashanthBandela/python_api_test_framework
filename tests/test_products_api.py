import base64
from urllib.parse import urlsplit

import pytest
from requests.auth import HTTPBasicAuth

from controllers.http_client import HttpClient
from tests.fruit_shop import assert_status

pytestmark = [pytest.mark.api, pytest.mark.tags("dev", "preprod")]
PHOTO = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8"
    "/x8AAwMCAO+ip1sAAAAASUVORK5CYII="
)


def test_product_lifecycle(products, product):
    product_id = product["id"]
    listed = assert_status(products.list(limit=1), 200).json()
    assert isinstance(listed["products"], list)
    body = assert_status(products.get(product_id), 200).json()
    assert body["name"] == product["payload"]["name"]
    body = assert_status(products.patch(product_id, {"price": 7.25}), 200).json()
    assert body["price"] == 7.25
    replacement = {"name": product["payload"]["name"], "price": 8.25}
    body = assert_status(products.replace(product_id, replacement), 200).json()
    assert body["name"] == replacement["name"] and body["price"] == replacement["price"]
    assert assert_status(products.get(product_id), 200).json()["price"] == 8.25
    assert_status(products.delete(product_id), 200)
    product["deleted"] = True
    assert_status(products.get(product_id), 404)


@pytest.mark.parametrize("method,path,kwargs,expected", [
    ("GET", "/products", {"params": {"limit": 0}}, 400),
    ("POST", "/products", {"json": {"name": "missing price"}}, 400),
    ("GET", "/products/-1", {}, 400),
    ("PUT", "/products/999999999", {"json": {"name": "missing", "price": 1}}, 404),
    ("PATCH", "/products/999999999", {"json": {"price": 1}}, 404),
    ("DELETE", "/products/999999999", {}, 404),
    ("GET", "/products/999999999/image", {}, 404),
])
def test_product_invalid_requests(api_client, method, path, kwargs, expected):
    assert_status(api_client.request(method, path, **kwargs), expected)


def test_get_existing_product_image(products, base_test):
    image_id = base_test.setting("FRUIT_SHOP_IMAGE_PRODUCT_ID") or "1"
    response = assert_status(products.get_photo(image_id), 200)
    assert response.headers["Content-Type"].startswith("image/")
    assert response.content


def test_upload_without_authorization(base_test, product):
    client = HttpClient(base_test.setting("BASE_URL"))
    try:
        response = client.request(
            "PUT", f"/products/{product['id']}/image",
            files={"file": ("photo.png", PHOTO, "image/png")},
        )
        assert_status(response, 400)
    finally:
        client.close()


@pytest.fixture
def image_auth(base_test):
    username = base_test.setting("FRUIT_SHOP_IMAGE_USERNAME")
    password = base_test.setting("FRUIT_SHOP_IMAGE_PASSWORD")
    if not username and not password:
        pytest.skip("Set FRUIT_SHOP_IMAGE_USERNAME and FRUIT_SHOP_IMAGE_PASSWORD")
    if not username or not password:
        pytest.fail("Both image upload credentials must be configured")
    if urlsplit(base_test.setting("BASE_URL") or "").scheme != "https":
        pytest.fail("Image upload credentials require an HTTPS BASE_URL")
    return HTTPBasicAuth(username, password)


def test_upload_image(image_auth, products, product):
    response = products.put_photo(product["id"], PHOTO, auth=image_auth, allow_redirects=False)
    assert_status(response, 200)
    image = assert_status(products.get_photo(product["id"]), 200)
    assert image.headers["Content-Type"].startswith("image/")
    assert image.content
