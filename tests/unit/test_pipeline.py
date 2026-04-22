"""Unit tests for src/tcg_pregrading/grading/pipeline.py."""

from decimal import Decimal
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from tcg_pregrading.grading.cert_cache import CertCache
from tcg_pregrading.grading.cert_extractor import CertExtractor
from tcg_pregrading.grading.pipeline import GradingPipeline
from tcg_pregrading.grading.psa_client import PSAClient
from tcg_pregrading.models.card import (
    CertExtractionResult,
    EbayListing,
    PSACardDetail,
)


def _mock_extractor(cert_number: str | None, confidence: str = "high") -> CertExtractor:
    extractor = MagicMock(spec=CertExtractor)
    extractor.extract_cert = AsyncMock(
        return_value=CertExtractionResult(
            item_id="item_001",
            cert_number=cert_number,
            confidence=confidence,
            raw_response="",
            image_url="http://img.jpg",
        )
    )
    return extractor


def _mock_psa_client(detail: PSACardDetail | None) -> MagicMock:
    psa = MagicMock(spec=PSAClient)
    psa.__aenter__ = AsyncMock(return_value=psa)
    psa.__aexit__ = AsyncMock(return_value=None)
    psa.get_cert = AsyncMock(return_value=detail)
    return psa


def _psa_detail() -> PSACardDetail:
    return PSACardDetail(
        cert_number="12345678",
        grade=10,
        grade_description="GEM MT 10",
        card_name="Luffy",
        year="2023",
        set_name="One Piece",
    )


def _empty_cache(tmp_path: Path) -> CertCache:
    return CertCache(tmp_path / "cache.json")


@pytest.fixture
def listings() -> list[EbayListing]:
    return [
        EbayListing(
            item_id=f"item_{i}",
            title=f"PSA 10 Card {i}",
            price=Decimal("99.99"),
            image_url="http://img.jpg",
        )
        for i in range(3)
    ]


async def test_run_processes_all_listings(
    listings: list[EbayListing], tmp_path: Path
) -> None:
    extractor = MagicMock()
    extractor.extract_cert = AsyncMock(
        side_effect=[
            CertExtractionResult(
                item_id=li.item_id,
                cert_number="12345678",
                confidence="high",
                raw_response="",
                image_url="http://img.jpg",
            )
            for li in listings
        ]
    )
    psa = _mock_psa_client(_psa_detail())

    with patch(
        "tcg_pregrading.grading.pipeline._download_image",
        new=AsyncMock(return_value=None),
    ):
        pipeline = GradingPipeline(
            extractor=extractor, psa_client=psa, cert_cache=_empty_cache(tmp_path)
        )
        result = await pipeline.run(listings, download_images=False)

    assert result.total == 3
    assert result.graded == 3
    assert result.no_cert == 0
    assert len(result.cards) == 3


async def test_run_skips_listing_with_no_cert(
    listings: list[EbayListing], tmp_path: Path
) -> None:
    responses = [
        CertExtractionResult(
            item_id=listings[0].item_id,
            cert_number="12345678",
            confidence="high",
            raw_response="",
            image_url="http://img.jpg",
        ),
        CertExtractionResult(
            item_id=listings[1].item_id,
            cert_number=None,
            confidence="none",
            raw_response="",
            image_url="http://img.jpg",
        ),
        CertExtractionResult(
            item_id=listings[2].item_id,
            cert_number="12345678",
            confidence="high",
            raw_response="",
            image_url="http://img.jpg",
        ),
    ]
    extractor = MagicMock(spec=CertExtractor)
    extractor.extract_cert = AsyncMock(side_effect=responses)
    psa = _mock_psa_client(_psa_detail())

    pipeline = GradingPipeline(
        extractor=extractor, psa_client=psa, cert_cache=_empty_cache(tmp_path)
    )
    result = await pipeline.run(listings, download_images=False)

    assert result.graded == 2
    assert result.no_cert == 1
    assert len(result.failures) == 1
    assert result.failures[0]["stage"] == "cert_extraction"


async def test_run_skips_listing_with_psa_not_found(
    listings: list[EbayListing], tmp_path: Path
) -> None:
    extractor = MagicMock()
    extractor.extract_cert = AsyncMock(
        side_effect=[
            CertExtractionResult(
                item_id=li.item_id,
                cert_number="12345678",
                confidence="high",
                raw_response="",
                image_url="http://img.jpg",
            )
            for li in listings
        ]
    )
    psa = _mock_psa_client(None)

    pipeline = GradingPipeline(
        extractor=extractor, psa_client=psa, cert_cache=_empty_cache(tmp_path)
    )
    result = await pipeline.run(listings, download_images=False)

    assert result.graded == 0
    assert result.psa_not_found == 3


async def test_run_without_image_download_skips_downloader(
    listings: list[EbayListing], tmp_path: Path
) -> None:
    extractor = MagicMock(spec=CertExtractor)
    extractor.extract_cert = AsyncMock(
        side_effect=[
            CertExtractionResult(
                item_id=li.item_id,
                cert_number="12345678",
                confidence="high",
                raw_response="",
                image_url="http://img.jpg",
            )
            for li in listings
        ]
    )
    psa = _mock_psa_client(_psa_detail())

    with patch(
        "tcg_pregrading.grading.pipeline._download_image", new=AsyncMock()
    ) as mock_dl:
        pipeline = GradingPipeline(
            extractor=extractor, psa_client=psa, cert_cache=_empty_cache(tmp_path)
        )
        result = await pipeline.run(listings, download_images=False)
        mock_dl.assert_not_called()

    for card in result.cards:
        assert card.local_image_path is None


async def test_run_uses_cache_and_skips_psa_api(
    listings: list[EbayListing], tmp_path: Path
) -> None:
    extractor = MagicMock(spec=CertExtractor)
    extractor.extract_cert = AsyncMock(
        side_effect=[
            CertExtractionResult(
                item_id=li.item_id,
                cert_number="12345678",
                confidence="high",
                raw_response="",
                image_url="http://img.jpg",
            )
            for li in listings
        ]
    )
    psa = _mock_psa_client(_psa_detail())

    cache = CertCache(tmp_path / "cache.json")
    await cache.set("12345678", _psa_detail())

    pipeline = GradingPipeline(extractor=extractor, psa_client=psa, cert_cache=cache)
    result = await pipeline.run(listings, download_images=False)

    psa.get_cert.assert_not_called()
    assert result.graded == 3
