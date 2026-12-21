from urllib.parse import urlsplit

import requests


class HttpClient:
    """Reusable HTTP transport; controllers retain responsibility for paths."""

    def __init__(self, base_url, session=None, timeout=15, follow_redirects=True):
        parsed = urlsplit(base_url)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            raise ValueError("BASE_URL must be an absolute http(s) URL")
        if parsed.query or parsed.fragment or parsed.username or parsed.password:
            raise ValueError("BASE_URL must not contain credentials, query, or fragment")
        self.base_url = base_url.rstrip("/")
        self.session = session or requests.Session()
        self.timeout = timeout
        self.follow_redirects = follow_redirects

    def request(self, method, path, **kwargs):
        if not path.startswith("/") or path.startswith("//"):
            raise ValueError("API paths must start with a single slash")
        kwargs.setdefault("allow_redirects", self.follow_redirects)
        return self.session.request(
            method, self.base_url + path, timeout=self.timeout, **kwargs
        )

    def close(self):
        self.session.close()
