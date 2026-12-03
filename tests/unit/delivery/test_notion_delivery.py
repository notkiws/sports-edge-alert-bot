from urllib.error import HTTPError, URLError

import pytest

from sports_edge.delivery.notion import NotionClient, NotionDeliveryError


class FakeTransport:
    def __init__(self, response: dict[str, object]) -> None:
        self.response = response
        self.calls: list[tuple[str, str, dict[str, str], object]] = []

    def __call__(self, url, method, headers, payload):
        self.calls.append((url, method, dict(headers), payload))
        return self.response


def test_create_page_posts_properties_to_database() -> None:
    transport = FakeTransport({"id": "page-1"})
    client = NotionClient(token="secret-abc", transport=transport)

    page_id = client.create_page("db-123", {"Home": {"rich_text": []}})

    assert page_id == "page-1"
    url, method, headers, payload = transport.calls[0]
    assert url == "https://api.notion.com/v1/pages"
    assert method == "POST"
    assert headers["Authorization"] == "Bearer secret-abc"
    assert headers["Notion-Version"] == "2022-06-28"
    assert payload == {
        "parent": {"database_id": "db-123"},
        "properties": {"Home": {"rich_text": []}},
    }


def test_query_database_follows_pagination() -> None:
    calls: list[dict[str, object]] = []

    def transport(url, method, headers, payload):
        calls.append(dict(payload or {}))
        if len(calls) == 1:
            return {"results": [{"id": "a"}], "has_more": True, "next_cursor": "c1"}
        return {"results": [{"id": "b"}], "has_more": False}

    client = NotionClient(token="secret-abc", transport=transport)

    rows = client.query_database("db-123")

    assert [row["id"] for row in rows] == ["a", "b"]
    assert calls[1]["start_cursor"] == "c1"


def test_http_error_does_not_expose_token() -> None:
    def transport(url, method, headers, payload):
        raise HTTPError(url, 401, "Unauthorized", {}, None)

    client = NotionClient(token="never-print-token", transport=transport)

    with pytest.raises(NotionDeliveryError) as error:
        client.create_page("db-123", {})

    assert "never-print-token" not in str(error.value)
    assert "401" in str(error.value)


def test_network_error_is_wrapped() -> None:
    def transport(url, method, headers, payload):
        raise URLError("boom")

    client = NotionClient(token="secret-abc", transport=transport)

    with pytest.raises(NotionDeliveryError, match="network"):
        client.create_page("db-123", {})


def test_rate_limit_is_retried_then_succeeds() -> None:
    attempts = 0
    waits: list[float] = []

    def transport(url, method, headers, payload):
        nonlocal attempts
        attempts += 1
        if attempts < 3:
            raise HTTPError(url, 429, "Too Many Requests", {}, None)
        return {"id": "page-1"}

    client = NotionClient(
        token="secret-abc",
        transport=transport,
        max_retries=3,
        sleep=waits.append,
    )

    assert client.create_page("db-123", {}) == "page-1"
    assert attempts == 3
    assert waits == [1.0, 2.0]
