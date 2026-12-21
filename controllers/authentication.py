from pathlib import Path
from urllib.parse import quote_plus, urlsplit

import requests
from requests.auth import HTTPBasicAuth


def _required(settings, name):
    value = settings(name)
    if not value:
        raise ValueError(f"{name} is required for the selected authentication")
    return value


def _https_url(value, name):
    parsed = urlsplit(value)
    if parsed.scheme != "https" or not parsed.hostname:
        raise ValueError(f"{name} must be an absolute HTTPS URL when using authentication")
    if parsed.username or parsed.password or parsed.fragment:
        raise ValueError(f"{name} must not contain credentials or a fragment")


def _client_certificate(settings):
    cert = settings("TLS_CLIENT_CERT")
    key = settings("TLS_CLIENT_KEY")
    if bool(cert) != bool(key):
        raise ValueError("TLS_CLIENT_CERT and TLS_CLIENT_KEY must be configured together")
    if cert:
        if not Path(cert).is_file() or not Path(key).is_file():
            raise ValueError("TLS client certificate and key must be existing files")
        return (cert, key)
    return None


def _oauth_token(settings, certificate, grant):
    url = _required(settings, "OAUTH_TOKEN_URL")
    _https_url(url, "OAUTH_TOKEN_URL")
    client_id = _required(settings, "OAUTH_CLIENT_ID")
    client_secret = _required(settings, "OAUTH_CLIENT_SECRET")
    payload = {
        "grant_type": "client_credentials" if grant == "oauth_client_credentials" else "password"
    }
    if grant == "oauth_password":
        payload["username"] = _required(settings, "OAUTH_USERNAME")
        payload["password"] = _required(settings, "OAUTH_PASSWORD")
    scope = settings("OAUTH_SCOPE")
    if scope:
        payload["scope"] = scope
    method = settings("OAUTH_CLIENT_AUTH_METHOD") or "body"
    if method == "body":
        payload.update(client_id=client_id, client_secret=client_secret)
        auth = None
    elif method == "basic":
        auth = HTTPBasicAuth(quote_plus(client_id), quote_plus(client_secret))
    else:
        raise ValueError("OAUTH_CLIENT_AUTH_METHOD must be 'body' or 'basic'")
    response = requests.post(
        url, data=payload, auth=auth, cert=certificate, timeout=15, allow_redirects=False
    )
    if response.status_code != 200:
        raise RuntimeError(f"OAuth token endpoint returned HTTP {response.status_code}")
    data = response.json()
    if not isinstance(data, dict) or not isinstance(data.get("access_token"), str):
        raise ValueError("OAuth token response must contain an access_token")
    if not data["access_token"] or str(data.get("token_type", "")).lower() != "bearer":
        raise ValueError("OAuth token response must contain a nonempty Bearer token")
    return data["access_token"]


def configure_authentication(session, base_url, settings):
    """Configure a requests session, returning whether credentials are in use."""
    mode = settings("AUTH_TYPE")
    if not mode:
        other_credentials = (
            "BASIC_USERNAME", "BASIC_PASSWORD", "API_KEY", "API_KEY_HEADER",
            "OAUTH_TOKEN_URL", "OAUTH_CLIENT_ID", "OAUTH_CLIENT_SECRET",
            "OAUTH_USERNAME", "OAUTH_PASSWORD",
        )
        if any(settings(name) for name in other_credentials):
            raise ValueError("Set AUTH_TYPE when authentication settings are configured")
        mode = "bearer" if settings("API_TOKEN") else "none"
    mode = mode.lower()
    certificate = _client_certificate(settings)
    if mode not in {"none", "bearer", "basic", "api_key", "oauth_client_credentials", "oauth_password", "mtls"}:
        raise ValueError(f"Unsupported AUTH_TYPE: {mode}")
    if mode == "mtls" and not certificate:
        raise ValueError("AUTH_TYPE=mtls requires TLS_CLIENT_CERT and TLS_CLIENT_KEY")
    if mode != "none" or certificate:
        _https_url(base_url, "BASE_URL")
    if certificate:
        session.cert = certificate
    if mode == "bearer":
        session.headers["Authorization"] = f"Bearer {_required(settings, 'API_TOKEN')}"
    elif mode == "basic":
        session.auth = HTTPBasicAuth(
            _required(settings, "BASIC_USERNAME"), _required(settings, "BASIC_PASSWORD")
        )
    elif mode == "api_key":
        session.headers[_required(settings, "API_KEY_HEADER")] = _required(settings, "API_KEY")
    elif mode in {"oauth_client_credentials", "oauth_password"}:
        session.headers["Authorization"] = f"Bearer {_oauth_token(settings, certificate, mode)}"
    return mode != "none" or certificate is not None
