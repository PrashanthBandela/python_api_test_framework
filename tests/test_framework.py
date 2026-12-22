import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
import yaml

from controllers.http_client import HttpClient
from controllers.products import ProductsController
from helpers.allure_results import merge_allure_results
from helpers.products import created_product_id, new_product


@pytest.mark.parametrize("artifacts", [("",), ("offline-test-report", "api-test-report")])
def test_merge_allure_results_for_single_and_multiple_artifacts(tmp_path, artifacts):
    root = tmp_path / "downloaded-results"
    for index, artifact in enumerate(artifacts):
        results = root / artifact / "allure-results"
        results.mkdir(parents=True)
        (results / f"{index}-result.json").write_text("{}", encoding="utf-8")
        (results / f"{index}-attachment.txt").write_text("attachment", encoding="utf-8")

    merged = tmp_path / "merged"
    assert merge_allure_results(root, merged) == len(artifacts)
    assert len(list(merged.glob("*-result.json"))) == len(artifacts)
    assert len(list(merged.glob("*-attachment.txt"))) == len(artifacts)


def test_merge_allure_results_rejects_duplicate_files(tmp_path):
    root = tmp_path / "downloaded-results"
    for artifact in ("offline", "api"):
        results = root / artifact / "allure-results"
        results.mkdir(parents=True)
        (results / "duplicate-result.json").write_text("{}", encoding="utf-8")

    with pytest.raises(ValueError, match="Duplicate Allure result file"):
        merge_allure_results(root, tmp_path / "merged")


def test_merge_allure_results_rejects_missing_results(tmp_path):
    with pytest.raises(ValueError, match="No Allure test results were produced"):
        merge_allure_results(tmp_path / "downloaded-results", tmp_path / "merged")


@pytest.fixture
def server():
    class Handler(BaseHTTPRequestHandler):
        def handle_request(self):
            length = int(self.headers.get("Content-Length", 0))
            self.server.received = (self.command, self.path, self.headers, self.rfile.read(length))
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"{}")

        do_GET = do_POST = do_PATCH = do_PUT = do_DELETE = handle_request

        def log_message(self, format, *args):
            pass

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=httpd.serve_forever)
    thread.start()
    yield httpd
    httpd.shutdown()
    thread.join()
    httpd.server_close()


def test_generated_product_names_are_valid_and_unique():
    names = [new_product()["name"] for _ in range(2)]
    assert all(0 < len(name) <= 30 for name in names)
    assert names[0] != names[1]


def test_product_controller_requests(server):
    client = HttpClient(f"http://127.0.0.1:{server.server_port}/shop/v2")
    controller = ProductsController(client)
    try:
        cases = [
            (lambda: controller.list(limit=100), "GET", "/shop/v2/products?limit=100"),
            (lambda: controller.create({"name": "test"}), "POST", "/shop/v2/products"),
            (lambda: controller.get("42"), "GET", "/shop/v2/products/42"),
            (lambda: controller.patch("42", {"price": 1}), "PATCH", "/shop/v2/products/42"),
            (lambda: controller.replace("42", {"price": 2}), "PUT", "/shop/v2/products/42"),
            (lambda: controller.put_photo("42", b"image"), "PUT", "/shop/v2/products/42/image"),
            (lambda: controller.get_photo("42"), "GET", "/shop/v2/products/42/image"),
            (lambda: controller.delete("42"), "DELETE", "/shop/v2/products/42"),
        ]
        for call, method, path in cases:
            assert call().status_code == 200
            actual_method, actual_path, headers, body = server.received
            assert (actual_method, actual_path) == (method, path)
            if method == "POST":
                assert json.loads(body) == {"name": "test"}
            if path.endswith("/image") and method == "PUT":
                assert "multipart/form-data" in headers["Content-Type"]
                assert b"image" in body
    finally:
        client.close()


@pytest.mark.parametrize("data", [
    {"id": 123}, {"self_link": "/shop/v2/products/123"},
    {"product_url": "https://example.test/shop/products/123"},
])
def test_created_product_id(data):
    class Response:
        headers = {}

        def json(self):
            return data

    assert created_product_id(Response()) == "123"


def test_created_product_rejects_unsafe_identifier():
    class Response:
        headers = {}

        def json(self):
            return {"id": ".."}

    with pytest.raises(ValueError):
        created_product_id(Response())


def test_invalid_base_url():
    with pytest.raises(ValueError):
        HttpClient("example.test")


def test_openapi_snapshot_has_expected_operations():
    path = Path(__file__).resolve().parents[1] / "fruit-shop-openapi.yaml"
    with path.open(encoding="utf-8") as file:
        spec = yaml.safe_load(file)
    assert spec["info"]["version"] == "2.2.0"
    operations = {(method.upper(), path) for path, methods in spec["paths"].items() for method in methods}
    assert operations == {
        ("GET", "/"), ("GET", "/api-docs"), ("GET", "/swagger-ui"),
        ("GET", "/products"), ("POST", "/products"),
        ("GET", "/products/{id}"), ("PUT", "/products/{id}"),
        ("PATCH", "/products/{id}"), ("DELETE", "/products/{id}"),
        ("GET", "/products/{id}/image"), ("PUT", "/products/{id}/image"),
        ("GET", "/vendors"), ("POST", "/vendors"),
        ("GET", "/vendors/{id}"), ("PUT", "/vendors/{id}"),
        ("GET", "/vendors/{id}/products"), ("PUT", "/vendors/{id}/products/{pid}"),
        ("GET", "/orders"), ("GET", "/orders/{id}"), ("GET", "/orders/{id}/items"),
        ("PUT", "/orders/{id}/actions/purchase"), ("PUT", "/orders/{id}/actions/cancel"),
        ("GET", "/customers"), ("GET", "/customers/{id}"),
        ("GET", "/customers/{id}/orders"), ("POST", "/customers/{id}/orders"),
    }
