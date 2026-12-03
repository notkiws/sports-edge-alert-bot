"""Minimal Notion REST transport with secret-safe errors."""

from __future__ import annotations

import json
import time
from collections.abc import Callable, Mapping
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

NOTION_VERSION = "2022-06-28"
BASE_URL = "https://api.notion.com/v1"

Transport = Callable[
    [str, str, Mapping[str, str], Mapping[str, Any] | None],
    Mapping[str, Any],
]


class NotionDeliveryError(RuntimeError):
    """Raised when Notion rejects or cannot complete a request."""


def _default_transport(
    url: str,
    method: str,
    headers: Mapping[str, str],
    payload: Mapping[str, Any] | None,
) -> Mapping[str, Any]:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    request = Request(url, data=data, method=method, headers=dict(headers))
    with urlopen(request, timeout=30) as response:  # noqa: S310
        result: object = json.loads(response.read().decode("utf-8"))
    if not isinstance(result, dict):
        raise NotionDeliveryError("Notion returned an invalid response")
    return result


class NotionClient:
    """Create and query pages through one explicitly configured token."""

    def __init__(
        self,
        token: str,
        *,
        transport: Transport = _default_transport,
        base_url: str = BASE_URL,
        max_retries: int = 3,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        if not token:
            raise ValueError("Notion token cannot be empty")
        if max_retries < 0:
            raise ValueError("max_retries cannot be negative")
        self._token = token
        self._transport = transport
        self._base_url = base_url.rstrip("/")
        self._max_retries = max_retries
        self._sleep = sleep

    def _request(
        self,
        path: str,
        method: str = "GET",
        payload: Mapping[str, Any] | None = None,
    ) -> Mapping[str, Any]:
        url = f"{self._base_url}/{path}"
        headers = {
            "Authorization": f"Bearer {self._token}",
            "Notion-Version": NOTION_VERSION,
            "Content-Type": "application/json",
        }
        for attempt in range(self._max_retries + 1):
            try:
                return self._transport(url, method, headers, payload)
            except HTTPError as error:
                code = error.code
                if code == 429 and attempt < self._max_retries:
                    self._sleep(float(2**attempt))
                    continue
                raise NotionDeliveryError(
                    f"Notion request failed with HTTP {code}"
                ) from None
            except URLError:
                raise NotionDeliveryError("Notion network request failed") from None
        raise AssertionError("retry loop exited unexpectedly")

    def create_page(
        self,
        database_id: str,
        properties: Mapping[str, Any],
    ) -> str:
        response = self._request(
            "pages",
            "POST",
            {"parent": {"database_id": database_id}, "properties": dict(properties)},
        )
        page_id = response.get("id")
        if not isinstance(page_id, str):
            raise NotionDeliveryError("Notion did not return a page ID")
        return page_id

    def query_database(
        self,
        database_id: str,
        *,
        page_size: int = 100,
    ) -> list[Mapping[str, Any]]:
        rows: list[Mapping[str, Any]] = []
        cursor: str | None = None
        while True:
            payload: dict[str, Any] = {"page_size": page_size}
            if cursor is not None:
                payload["start_cursor"] = cursor
            response = self._request(f"databases/{database_id}/query", "POST", payload)
            results = response.get("results")
            if not isinstance(results, list):
                raise NotionDeliveryError("Notion query did not return results")
            rows.extend(item for item in results if isinstance(item, Mapping))
            if not response.get("has_more"):
                break
            next_cursor = response.get("next_cursor")
            if not isinstance(next_cursor, str):
                raise NotionDeliveryError("Notion query returned an invalid cursor")
            cursor = next_cursor
        return rows
