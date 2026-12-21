import re
from base64 import urlsafe_b64encode
from urllib.parse import urlsplit
from uuid import uuid4


def new_product():
    identifier = urlsafe_b64encode(uuid4().bytes).decode("ascii").rstrip("=")
    return {"name": f"test-{identifier}", "price": 123.3}


def created_product_id(response):
    """Use only the identifier of the newly created resource, never its host."""
    data = response.json()
    if not isinstance(data, dict):
        raise ValueError("Create response must be a JSON object")
    reference = data.get("id") or data.get("self_link") or data.get("product_url") or response.headers.get("Location")
    if reference is None:
        raise ValueError("Create response lacks product_url, id, and Location")
    candidate = str(reference)
    if "/" in candidate:
        candidate = urlsplit(candidate).path.rstrip("/").rsplit("/", 1)[-1]
    if not re.fullmatch(r"[A-Za-z0-9_-]+", candidate):
        raise ValueError("Create response contains an invalid product identifier")
    return candidate
