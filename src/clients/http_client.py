"""Shared JSON requests to repository and aggregator APIs."""

import json
from base64 import b64encode
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from ..utils.references import USER_AGENT


def retry_after_seconds(value: str | None) -> float:
    """Read a Retry-After delay or HTTP date. Missing or invalid values add no delay."""
    value = (value or "").strip()
    if not value:
        return 0
    if value.isascii() and value.isdecimal():
        return float(value)
    try:
        deadline = parsedate_to_datetime(value)
        if deadline.tzinfo is None:
            deadline = deadline.replace(tzinfo=timezone.utc)
        return max(0, (deadline - datetime.now(timezone.utc)).total_seconds())
    except (TypeError, ValueError, OverflowError):
        return 0


def fetch_json(
    url: str,
    *,
    service: str,
    timeout: int = 30,
    token: str | None = None,
    basic_auth: tuple[str, str] | None = None,
    accept: str = "application/json",
    user_agent: str = USER_AGENT,
    form: dict[str, str] | None = None,
    json_body: dict[str, Any] | None = None,
    array: bool = False,
) -> dict[str, Any] | list:
    headers = {"Accept": accept, "User-Agent": user_agent}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = None
    if form is not None:
        if json_body is not None:
            raise ValueError("A request accepts one body encoding.")
        data = urlencode(form).encode("utf-8")
        headers["Content-Type"] = "application/x-www-form-urlencoded"
    elif json_body is not None:
        data = json.dumps(json_body).encode("utf-8")
        headers["Content-Type"] = "application/json"

    request = Request(url, data=data, headers=headers)
    if basic_auth is not None:
        username, password = basic_auth
        credentials = b64encode(f"{username}:{password}".encode("utf-8")).decode("ascii")
        request.add_unredirected_header("Authorization", f"Basic {credentials}")
    with urlopen(request, timeout=timeout) as response:
        raw_response = response.read()

    try:
        payload = json.loads(raw_response)
    except (json.JSONDecodeError, UnicodeDecodeError) as error:
        raise ValueError(f"{service} didn't return valid JSON.") from error
    if not isinstance(payload, list if array else dict):
        expected = "an array" if array else "an object"
        raise ValueError(f"{service} must return {expected} in its JSON response.")
    return payload
