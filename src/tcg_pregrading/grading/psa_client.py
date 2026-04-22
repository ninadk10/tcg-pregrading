"""Async client for the PSA public cert verification API."""

from __future__ import annotations

import asyncio
import re
from types import TracebackType
from typing import Any

import httpx

from tcg_pregrading.config import get_settings
from tcg_pregrading.models.card import PSACardDetail
from tcg_pregrading.utils.logging import get_logger

logger = get_logger(__name__)

_MAX_RETRIES = 3


class PSAClient:
    """Async context manager for the PSA public cert API.

    Usage:
        async with PSAClient() as client:
            detail = await client.get_cert("12345678")

    Pass http_client for testing to avoid real network calls.
    """

    def __init__(
        self,
        http_client: httpx.AsyncClient | None = None,
        base_url: str | None = None,
    ) -> None:
        """Configure API key and base URL; accepts injectable http_client for tests."""
        settings = get_settings()
        if settings.psa_api_key is None:
            raise ValueError("PSA_API_KEY is not set")
        self._api_key = settings.psa_api_key.get_secret_value()
        self._base_url = (base_url or settings.psa_api_base_url).rstrip("/")
        self._external_client = http_client
        self._client: httpx.AsyncClient | None = None

    async def __aenter__(self) -> PSAClient:
        """Open (or reuse) the underlying httpx client."""
        if self._external_client is not None:
            self._client = self._external_client
        else:
            self._client = httpx.AsyncClient(timeout=10.0)
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        """Close the httpx client unless it was injected externally."""
        if self._external_client is None and self._client is not None:
            await self._client.aclose()

    async def get_cert(self, cert_number: str) -> PSACardDetail | None:
        """Look up a cert number.

        Returns None on 404. Raises httpx.HTTPStatusError on other HTTP errors.
        Retries up to 3 times on 429 with exponential backoff.
        """
        assert self._client is not None, "Use PSAClient as an async context manager"

        cert_number = re.sub(r"\s+", "", cert_number)
        url = f"{self._base_url}/cert/GetByCertNumber/{cert_number}"
        headers = {"Authorization": f"Bearer {self._api_key}"}

        for attempt in range(_MAX_RETRIES):
            response = await self._client.get(url, headers=headers)

            if response.status_code == 404:
                logger.debug("PSA cert %s not found", cert_number)
                return None

            if response.status_code == 429:
                wait = 5 * (2**attempt)  # 5s, 10s, 20s
                logger.warning(
                    "PSA rate limit hit, waiting %ds (attempt %d)", wait, attempt + 1
                )
                await asyncio.sleep(wait)
                continue

            response.raise_for_status()
            return self._build_card_detail(cert_number, response.json())

        # Exhausted retries on 429
        raise httpx.HTTPStatusError(
            f"PSA rate limit exceeded after {_MAX_RETRIES} retries",
            request=response.request,
            response=response,
        )

    def _build_card_detail(
        self, cert_number: str, raw: dict[str, Any]
    ) -> PSACardDetail:
        """Map PSA API JSON to PSACardDetail."""
        cert = raw.get("PSACert", raw)  # some endpoints wrap, some don't
        grade_str = cert.get("CardGrade") or cert.get("Grade") or ""
        grade = _parse_grade(grade_str)

        return PSACardDetail(
            cert_number=cert_number,
            grade=grade,
            grade_description=cert.get("GradeDescription", ""),
            card_name=cert.get("Subject", cert.get("CardName", "")),
            year=cert.get("Year") or None,
            set_name=cert.get("CardSet", cert.get("Set")) or None,
            variety=cert.get("Variety") or None,
            is_qualifier=bool(cert.get("IsQualifier", False)),
            psa_raw=raw,
        )


def _parse_grade(grade_str: str) -> int:
    """Extract the numeric grade from a PSA grade description.

    PSA returns strings like 'GEM MT 10', 'MINT 9', 'NM-MT 8', 'AUTH'.
    Extracts the trailing integer; returns 0 for ungraded/authentic slabs.
    """
    match = re.search(r"(\d+)(?:\.\d+)?\s*$", grade_str.strip())
    return int(match.group(1)) if match else 0
