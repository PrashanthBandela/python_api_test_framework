import pytest

from tests.fruit_shop import assert_status

pytestmark = [pytest.mark.api, pytest.mark.tags("dev", "preprod")]


def test_order_purchase_and_cancel(api_client, order_id):
    listed = assert_status(api_client.request("GET", "/orders", params={"limit": 1}), 200).json()
    assert isinstance(listed["orders"], list)
    order = assert_status(api_client.request("GET", f"/orders/{order_id}"), 200).json()
    assert order["state"] == "CREATED"
    items = assert_status(api_client.request("GET", f"/orders/{order_id}/items"), 200).json()
    assert items["items"] and items["items"][0]["quantity"] == 1
    order = assert_status(api_client.request("PUT", f"/orders/{order_id}/actions/purchase"), 200).json()
    assert order["state"] == "ORDERED"
    order = assert_status(api_client.request("PUT", f"/orders/{order_id}/actions/cancel"), 200).json()
    assert order["state"] == "CANCELED"


@pytest.mark.parametrize("method,path,kwargs,expected", [
    ("GET", "/orders", {"params": {"state": "INVALID"}}, 400),
    ("GET", "/orders/999999999", {}, 404),
    ("GET", "/orders/999999999/items", {}, 404),
    ("PUT", "/orders/999999999/actions/purchase", {}, 404),
    ("PUT", "/orders/999999999/actions/cancel", {}, 404),
])
def test_order_invalid_requests(api_client, method, path, kwargs, expected):
    assert_status(api_client.request(method, path, **kwargs), expected)
