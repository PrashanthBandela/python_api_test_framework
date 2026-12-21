import pytest

from tests.fruit_shop import assert_status

pytestmark = [pytest.mark.api, pytest.mark.tags("dev", "preprod")]


def test_customers_and_customer_orders(api_client, customer_id):
    body = assert_status(api_client.request("GET", "/customers", params={"limit": 1}), 200).json()
    assert isinstance(body["customers"], list)
    body = assert_status(api_client.request("GET", f"/customers/{customer_id}"), 200).json()
    assert body["firstname"] and body["lastname"]
    body = assert_status(api_client.request("GET", f"/customers/{customer_id}/orders"), 200).json()
    assert isinstance(body["orders"], list)


@pytest.mark.parametrize("method,path,kwargs,expected", [
    ("GET", "/customers", {"params": {"limit": 0}}, 400),
    ("GET", "/customers/999999999", {}, 404),
    ("GET", "/customers/-1/orders", {}, 400),
    ("POST", "/customers/999999999/orders", {"json": {"items": [{"product": 1, "quantity": 1}]}}, 404),
])
def test_customer_invalid_requests(api_client, method, path, kwargs, expected):
    assert_status(api_client.request(method, path, **kwargs), expected)
