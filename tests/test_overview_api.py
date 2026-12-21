import pytest
import yaml

from tests.fruit_shop import assert_status

pytestmark = [pytest.mark.api, pytest.mark.tags("dev", "preprod")]


def test_overview(api_client):
    body = assert_status(api_client.request("GET", "/"), 200).json()
    assert {"products_link", "vendors_link", "orders_link"} <= body["links"].keys()
    assert {"openapi", "swagger_ui"} <= body["description"].keys()


def test_api_docs(api_client):
    response = assert_status(
        api_client.request("GET", "/api-docs", headers={"Accept": "application/x-yaml"}), 200
    )
    assert yaml.safe_load(response.content)["info"]["title"] == "Fruit Shop API"


def test_api_docs_rejects_json_accept(api_client):
    assert_status(api_client.request("GET", "/api-docs", headers={"Accept": "application/json"}), 406)


def test_swagger_ui_route(api_client):
    response = api_client.request("GET", "/swagger-ui")
    if response.status_code == 404 and api_client.base_url == "https://api.predic8.de/shop/v2":
        pytest.xfail("Published /swagger-ui route currently returns 404 on Predic8")
    assert_status(response, 200)


@pytest.mark.parametrize("path", ["/", "/api-docs", "/swagger-ui"])
def test_overview_unsupported_method(api_client, path):
    assert_status(api_client.request("POST", path), 405)
