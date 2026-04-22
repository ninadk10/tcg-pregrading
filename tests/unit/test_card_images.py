"""Unit tests for ingest/card_images.py."""

import hashlib
from decimal import Decimal
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import httpx
from ingest.card_images import batch_download, download_image

from tcg_pregrading.models.card import GradedCard


def _make_http_ok(content: bytes = b"fake-image-data") -> MagicMock:
    response = MagicMock(spec=httpx.Response)
    response.status_code = 200
    response.content = content
    response.raise_for_status.return_value = None
    client = MagicMock(spec=httpx.AsyncClient)
    client.get = AsyncMock(return_value=response)
    return client


def _make_http_error() -> MagicMock:
    response = MagicMock(spec=httpx.Response)
    response.status_code = 404
    response.raise_for_status.side_effect = httpx.HTTPStatusError(
        "404", request=MagicMock(), response=response
    )
    client = MagicMock(spec=httpx.AsyncClient)
    client.get = AsyncMock(return_value=response)
    return client


def _make_card(
    grade: int = 10, url: str = "http://img.example.com/a.jpg"
) -> GradedCard:
    return GradedCard(
        item_id="x",
        title="test",
        price=Decimal("99.99"),
        cert_number="12345678",
        grade=grade,
        grade_description="GEM MT 10",
        card_name="Luffy",
        year="2023",
        set_name="One Piece",
        image_url=url,
        extraction_confidence="high",
    )


async def test_download_image_saves_to_correct_path(tmp_path: Path) -> None:
    url = "http://img.example.com/a.jpg"
    client = _make_http_ok()
    result = await download_image(client, url, tmp_path, grade=10)

    expected_hash = hashlib.md5(url.encode()).hexdigest()
    expected_path = tmp_path / "10" / f"{expected_hash}.jpg"

    assert result.status == "ok"
    assert result.local_path == expected_path
    assert expected_path.exists()
    assert expected_path.read_bytes() == b"fake-image-data"


async def test_download_image_creates_grade_directory(tmp_path: Path) -> None:
    url = "http://img.example.com/b.jpg"
    client = _make_http_ok()
    result = await download_image(client, url, tmp_path, grade=9)
    assert (tmp_path / "9").is_dir()
    assert result.status == "ok"


async def test_download_image_handles_http_error(tmp_path: Path) -> None:
    url = "http://img.example.com/c.jpg"
    client = _make_http_error()
    result = await download_image(client, url, tmp_path, grade=10)
    assert result.status != "ok"
    assert result.local_path is None


async def test_download_image_handles_network_exception(tmp_path: Path) -> None:
    url = "http://img.example.com/d.jpg"
    client = MagicMock(spec=httpx.AsyncClient)
    client.get = AsyncMock(side_effect=httpx.ConnectError("refused"))
    result = await download_image(client, url, tmp_path, grade=10)
    assert result.local_path is None
    assert "refused" in result.status


async def test_batch_download_returns_all_results(tmp_path: Path) -> None:
    cards = [_make_card(url=f"http://img.example.com/{i}.jpg") for i in range(5)]

    call_count = 0

    async def _fake_get(url: str, timeout: float = 10.0) -> MagicMock:
        nonlocal call_count
        call_count += 1
        response = MagicMock(spec=httpx.Response)
        response.status_code = 200
        response.content = b"img"
        response.raise_for_status.return_value = None
        return response

    mock_client = MagicMock(spec=httpx.AsyncClient)
    mock_client.get = _fake_get
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock(return_value=None)

    import unittest.mock as _mock

    with _mock.patch("ingest.card_images.httpx.AsyncClient", return_value=mock_client):
        results = await batch_download(cards, tmp_path, concurrency=3)

    assert len(results) == 5
    assert all(r.status == "ok" for r in results)
