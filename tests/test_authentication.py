import os
from unittest.mock import Mock

import pytest
import requests
from requests.auth import HTTPBasicAuth

from controllers.authentication import configure_authentication
from tests.basetest import BaseTest


@pytest.fixture
def clean_settings(monkeypatch):
    prefixes = ("BASE_URL", "AUTH_TYPE", "API_TOKEN", "API_KEY", "BASIC_",
                "OAUTH_", "TLS_CLIENT_")
    for name in list(os.environ):
        if name.startswith(prefixes):
            monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("ENVIRONMENT", "dev")
    yield
    for name in list(os.environ):
        if name.startswith(prefixes):
            os.environ.pop(name, None)


class TestAuthentication:
    @pytest.mark.parametrize(
        ("settings", "expected_header", "expected_auth"),
        [
            ({}, None, None),
            ({"API_TOKEN": "token"}, "Bearer token", None),
            ({"AUTH_TYPE": "bearer", "API_TOKEN": "token"}, "Bearer token", None),
            ({"AUTH_TYPE": "basic", "BASIC_USERNAME": "user", "BASIC_PASSWORD": "pass"},
             None, HTTPBasicAuth("user", "pass")),
        ],
    )
    def test_common_authentication(self, settings, expected_header, expected_auth):
        with requests.Session() as session:
            authenticated = configure_authentication(session, "https://api.example.test", settings.get)
            assert session.headers.get("Authorization") == expected_header
            assert session.auth == expected_auth
            assert authenticated == bool(settings)

    def test_api_key_header(self):
        settings = {"AUTH_TYPE": "api_key", "API_KEY_HEADER": "X-API-Key", "API_KEY": "value"}
        with requests.Session() as session:
            assert configure_authentication(session, "https://api.example.test", settings.get)
            assert session.headers["X-API-Key"] == "value"

    @pytest.mark.parametrize("mode", ["oauth_client_credentials", "oauth_password"])
    @pytest.mark.parametrize("method", ["body", "basic"])
    def test_oauth_grants(self, mode, method, monkeypatch):
        settings = {
            "AUTH_TYPE": mode.upper(),
            "OAUTH_TOKEN_URL": "https://identity.example.test/token",
            "OAUTH_CLIENT_ID": "client",
            "OAUTH_CLIENT_SECRET": "secret",
            "OAUTH_SCOPE": "read",
            "OAUTH_USERNAME": "user",
            "OAUTH_PASSWORD": "pass",
            "OAUTH_CLIENT_AUTH_METHOD": method,
        }
        response = Mock(status_code=200)
        response.json.return_value = {"access_token": "oauth-token", "token_type": "Bearer"}
        post = Mock(return_value=response)
        monkeypatch.setattr("controllers.authentication.requests.post", post)
        with requests.Session() as session:
            assert configure_authentication(session, "https://api.example.test", settings.get)
            assert session.headers["Authorization"] == "Bearer oauth-token"
        kwargs = post.call_args.kwargs
        assert kwargs["allow_redirects"] is False
        assert kwargs["timeout"] == 15
        assert kwargs["data"]["scope"] == "read"
        assert kwargs["data"]["grant_type"] == (
            "client_credentials" if mode == "oauth_client_credentials" else "password"
        )
        if mode == "oauth_password":
            assert kwargs["data"]["username"] == "user"
            assert kwargs["data"]["password"] == "pass"
        if method == "basic":
            assert kwargs["auth"] == HTTPBasicAuth("client", "secret")
            assert "client_secret" not in kwargs["data"]
        else:
            assert kwargs["auth"] is None
            assert kwargs["data"]["client_secret"] == "secret"

    @pytest.mark.parametrize(
        "response",
        [
            Mock(status_code=401),
            Mock(status_code=302),
            Mock(status_code=200, json=Mock(return_value={"access_token": "token"})),
            Mock(status_code=200, json=Mock(return_value={"access_token": "", "token_type": "Bearer"})),
        ],
    )
    def test_oauth_failure_is_reported(self, response, monkeypatch):
        settings = {
            "AUTH_TYPE": "oauth_client_credentials",
            "OAUTH_TOKEN_URL": "https://identity.example.test/token",
            "OAUTH_CLIENT_ID": "client",
            "OAUTH_CLIENT_SECRET": "secret",
        }
        monkeypatch.setattr("controllers.authentication.requests.post", Mock(return_value=response))
        with requests.Session() as session:
            with pytest.raises((ValueError, RuntimeError)):
                configure_authentication(session, "https://api.example.test", settings.get)

    def test_mtls_alone_and_with_bearer(self, tmp_path):
        cert = tmp_path / "client.crt"
        key = tmp_path / "client.key"
        cert.touch()
        key.touch()
        settings = {
            "AUTH_TYPE": "mtls",
            "TLS_CLIENT_CERT": str(cert),
            "TLS_CLIENT_KEY": str(key),
        }
        with requests.Session() as session:
            assert configure_authentication(session, "https://api.example.test", settings.get)
            assert session.cert == (str(cert), str(key))
        settings.update(AUTH_TYPE="bearer", API_TOKEN="token")
        with requests.Session() as session:
            configure_authentication(session, "https://api.example.test", settings.get)
            assert session.cert == (str(cert), str(key))
            assert session.headers["Authorization"] == "Bearer token"

    @pytest.mark.parametrize(
        "settings",
        [
            {"AUTH_TYPE": "bearer"},
            {"AUTH_TYPE": "basic", "BASIC_USERNAME": "user"},
            {"AUTH_TYPE": "api_key", "API_KEY": "value"},
            {"AUTH_TYPE": "mtls"},
            {"TLS_CLIENT_CERT": "missing"},
            {"AUTH_TYPE": "unsupported"},
            {"API_KEY": "value"},
            {"OAUTH_CLIENT_ID": "client"},
        ],
    )
    def test_invalid_authentication_fails(self, settings):
        with requests.Session() as session:
            with pytest.raises(ValueError):
                configure_authentication(session, "https://api.example.test", settings.get)

    def test_authenticated_http_and_insecure_token_url_are_rejected(self, monkeypatch):
        with requests.Session() as session:
            with pytest.raises(ValueError, match="HTTPS"):
                configure_authentication(
                    session, "http://api.example.test", {"AUTH_TYPE": "bearer", "API_TOKEN": "secret"}.get
                )
            post = Mock()
            monkeypatch.setattr("controllers.authentication.requests.post", post)
            with pytest.raises(ValueError, match="HTTPS"):
                configure_authentication(session, "https://api.example.test", {
                    "AUTH_TYPE": "oauth_client_credentials",
                    "OAUTH_TOKEN_URL": "http://identity.example.test/token",
                }.get)
            post.assert_not_called()

    def test_base_test_selects_environment_and_disables_authenticated_redirects(self, 
        tmp_path, monkeypatch, clean_settings
    ):
        path = tmp_path / "settings"
        path.write_text(
            "BASE_URL=https://default.example.test\n"
            "BASE_URL_PREPROD=https://preprod.example.test\n"
            "AUTH_TYPE=bearer\nAPI_TOKEN=token\n"
        )
        for name in ("BASE_URL", "BASE_URL_PREPROD", "AUTH_TYPE", "API_TOKEN"):
            monkeypatch.delenv(name, raising=False)
        monkeypatch.setenv("ENVIRONMENT", "preprod")
        client = BaseTest(path).create_client()
        try:
            assert client.base_url == "https://preprod.example.test"
            assert client.follow_redirects is False
        finally:
            client.close()

    def test_base_test_loads_local_settings_without_overriding_environment(self, 
        tmp_path, monkeypatch, clean_settings
    ):
        env_file = tmp_path / ".secrets_env"
        env_file.write_text("BASE_URL=https://file.example.test\nAPI_TOKEN=file-token\n")
        monkeypatch.setenv("BASE_URL", "https://environment.example.test")
        client = BaseTest(env_file).create_client()
        try:
            assert client.base_url == "https://environment.example.test"
            assert client.session.headers["Authorization"] == "Bearer file-token"
        finally:
            client.close()

    def test_base_test_requires_url(self, tmp_path, clean_settings):
        with pytest.raises(ValueError, match="BASE_URL"):
            BaseTest(tmp_path / "missing").create_client()

    def test_invalid_environment_is_reported(self, tmp_path, monkeypatch):
        monkeypatch.setenv("ENVIRONMENT", "typo")
        with pytest.raises(ValueError, match="ENVIRONMENT"):
            BaseTest(tmp_path / "missing")

    def test_base_test_can_trigger_cron_job(self, tmp_path, monkeypatch):
        runner = Mock()
        factory = Mock(return_value=runner)
        monkeypatch.setattr("controllers.kubernetes_jobs.CronJobRunner", factory)
        monkeypatch.setenv("ENVIRONMENT", "dev")
        base = BaseTest(tmp_path / "missing")
        base.trigger_cron_job("scheduled", "test-ns", "test-job", replacement="task")
        factory.assert_called_once_with(in_cluster=False, context=None)
        runner.run_job_from_cron.assert_called_once_with(
            "scheduled", "test-ns", "test-job", "task", 1200, 10
        )
