import pytest

from controllers.products import ProductsController
from tests.basetest import BaseTest

pytest_plugins = ["tests.fruit_shop"]


@pytest.fixture
def base_test():
    return BaseTest()


@pytest.fixture
def products(base_test):
    client = base_test.create_client()
    yield ProductsController(client)
    client.close()


@pytest.fixture
def api_client(base_test):
    client = base_test.create_client()
    yield client
    client.close()
