"""Unit tests for src/tcg_pregrading/grading/psa_client.py."""

from typing import Any
from unittest.mock import AsyncMock, MagicMock

import httpx
import pytest

from tcg_pregrading.grading.psa_client import PSAClient, _parse_grade


def _make_http_client(
    status: int, json_data: dict[str, Any] | None = None
) -> MagicMock:
    response = MagicMock(spec=httpx.Response)
    response.status_code = status
    if json_data is not None:
        response.json.return_value = json_data
    if status >= 400:
        response.raise_for_status.side_effect = httpx.HTTPStatusError(
            f"HTTP {status}", request=MagicMock(), response=response
        )
    else:
        response.raise_for_status.return_value = None
    client = MagicMock(spec=httpx.AsyncClient)
    client.get = AsyncMock(return_value=response)
    return client


@pytest.fixture(autouse=True)
def patch_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PSA_API_KEY", "test-key")


async def test_get_cert_returns_detail_on_200(sample_psa_raw: dict[str, Any]) -> None:
    http = _make_http_client(200, sample_psa_raw)
    async with PSAClient(http_client=http) as client:
        detail = await client.get_cert("12345678")
    assert detail is not None
    assert detail.cert_number == "12345678"
    assert detail.grade == 10
    assert detail.grade_description == "GEM MT 10"
    assert detail.card_name == "Monkey D Luffy"
    assert detail.year == "2023"
    assert detail.set_name == "One Piece Card Game"


async def test_get_cert_returns_none_on_404() -> None:
    http = _make_http_client(404)
    async with PSAClient(http_client=http) as client:
        result = await client.get_cert("00000000")
    assert result is None


async def test_get_cert_raises_on_500() -> None:
    http = _make_http_client(500)
    async with PSAClient(http_client=http) as client:
        with pytest.raises(httpx.HTTPStatusError):
            await client.get_cert("12345678")


async def test_get_cert_retries_on_429(
    monkeypatch: pytest.MonkeyPatch, sample_psa_raw: dict[str, Any]
) -> None:
    monkeypatch.setattr("tcg_pregrading.grading.psa_client.asyncio.sleep", AsyncMock())

    rate_response = MagicMock(spec=httpx.Response)
    rate_response.status_code = 429
    rate_response.raise_for_status.return_value = None

    ok_response = MagicMock(spec=httpx.Response)
    ok_response.status_code = 200
    ok_response.json.return_value = sample_psa_raw
    ok_response.raise_for_status.return_value = None

    http = MagicMock(spec=httpx.AsyncClient)
    http.get = AsyncMock(side_effect=[rate_response, rate_response, ok_response])

    async with PSAClient(http_client=http) as client:
        detail = await client.get_cert("12345678")

    assert detail is not None
    assert http.get.call_count == 3


def test_build_card_detail_maps_fields(sample_psa_raw: dict[str, Any]) -> None:
    import os

    os.environ["PSA_API_KEY"] = "test-key"
    client = PSAClient.__new__(PSAClient)
    client._api_key = "test-key"
    client._base_url = "https://api.psacard.com/publicapi"
    client._external_client = MagicMock()
    client._client = None

    detail = client._build_card_detail("12345678", sample_psa_raw)
    assert detail.cert_number == "12345678"
    assert detail.grade == 10
    assert detail.card_name == "Monkey D Luffy"
    assert detail.is_qualifier is False


def test_build_card_detail_handles_missing_grade() -> None:
    import os

    os.environ["PSA_API_KEY"] = "test-key"
    client = PSAClient.__new__(PSAClient)
    client._api_key = "test-key"
    client._base_url = "https://api.psacard.com/publicapi"
    client._external_client = MagicMock()
    client._client = None

    raw = {"PSACert": {"CertNumber": "x", "GradeDescription": "", "Subject": "test"}}
    detail = client._build_card_detail("x", raw)
    assert detail.grade == 0


@pytest.mark.parametrize(
    "grade_str,expected",
    [
        ("GEM MT 10", 10),
        ("MINT 9", 9),
        ("NM-MT 8", 8),
        ("EX-MT 6", 6),
        ("POOR 1", 1),
        ("10", 10),
        ("AUTH", 0),
        ("", 0),
    ],
)
def test_parse_grade(grade_str: str, expected: int) -> None:
    assert _parse_grade(grade_str) == expected


async def test_get_cert_removes_internal_whitespace() -> None:
    http = _make_http_client(404)
    async with PSAClient(http_client=http) as client:
        result = await client.get_cert("14852416 3")
    assert result is None
    call_url = http.get.call_args[0][0]
    assert " " not in call_url
    assert call_url.endswith("/148524163")
