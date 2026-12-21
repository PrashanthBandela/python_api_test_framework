import pytest

from helpers.products import created_product_id, new_product


def assert_status(response, expected):
    assert response.status_code == expected, (
        f"Expected {expected}, got {response.status_code}: {response.text[:500]}"
    )
    return response


def collection(client, resource):
    response = assert_status(client.request("GET", f"/{resource}", params={"limit": 1}), 200)
    entries = response.json()[resource]
    assert entries, f"No {resource} available in the test environment"
    return entries[0]["id"]


@pytest.fixture
def product(products):
    payload = new_product()
    response = assert_status(products.create(payload), 201)
    try:
        product_id = created_product_id(response)
    except (ValueError, KeyError) as exc:
        pytest.fail(f"Created product has no usable identifier; manual cleanup may be required: {exc}")
    state = {"id": product_id, "payload": payload, "deleted": False}
    yield state
    if not state["deleted"]:
        assert_status(products.delete(product_id), 200)


@pytest.fixture
def customer_id(api_client):
    return collection(api_client, "customers")


@pytest.fixture
def existing_product_id(api_client):
    return collection(api_client, "products")


def create_order(client, customer_id, product_id):
    response = assert_status(
        client.request(
            "POST", f"/customers/{customer_id}/orders",
            json={"items": [{"product": product_id, "quantity": 1}]},
        ),
        201,
    )
    body = response.json()
    assert isinstance(body.get("id"), int), "Created order has no ID; manual cleanup may be required"
    return body["id"]


@pytest.fixture
def order_id(api_client, customer_id, existing_product_id):
    order_id = create_order(api_client, customer_id, existing_product_id)
    yield order_id
    response = assert_status(api_client.request("GET", f"/orders/{order_id}"), 200)
    if response.json()["state"] in ("CREATED", "ORDERED"):
        assert_status(api_client.request("PUT", f"/orders/{order_id}/actions/cancel"), 200)
