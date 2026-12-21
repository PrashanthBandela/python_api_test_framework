from uuid import uuid4

import pytest

from tests.fruit_shop import assert_status

pytestmark = [pytest.mark.api, pytest.mark.tags("dev", "preprod")]


def test_vendor_lifecycle(api_client, product):
    name = f"pytest-{uuid4().hex[:12]}"
    listed = assert_status(api_client.request("GET", "/vendors", params={"limit": 1}), 200).json()
    assert isinstance(listed["vendors"], list)
    created = assert_status(api_client.request("POST", "/vendors", json={"name": name}), 201).json()
    vendor_id = created["id"]
    assert assert_status(api_client.request("GET", f"/vendors/{vendor_id}"), 200).json()["name"] == name
    updated = name + "-updated"
    body = assert_status(api_client.request("PUT", f"/vendors/{vendor_id}", json={"name": updated}), 200).json()
    assert body["name"] == updated
    assert_status(api_client.request("PUT", f"/vendors/{vendor_id}/products/{product['id']}"), 200)
    body = assert_status(api_client.request("GET", f"/vendors/{vendor_id}/products"), 200).json()
    assert any(str(item["id"]) == product["id"] for item in body["products"])


@pytest.mark.parametrize("method,path,kwargs,expected", [
    ("GET", "/vendors", {"params": {"limit": 0}}, 400),
    ("POST", "/vendors", {"json": {}}, 400),
    ("GET", "/vendors/999999999", {}, 404),
    ("PUT", "/vendors/999999999", {"json": {"name": "missing"}}, 404),
    ("GET", "/vendors/999999999/products", {}, 404),
    ("PUT", "/vendors/999999999/products/999999999", {}, 404),
])
def test_vendor_invalid_requests(api_client, method, path, kwargs, expected):
    assert_status(api_client.request(method, path, **kwargs), expected)
