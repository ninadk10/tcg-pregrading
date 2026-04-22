"""Unit tests for src/tcg_pregrading/grading/cert_extractor.py."""

from unittest.mock import AsyncMock, MagicMock

import anthropic
import pytest

from tcg_pregrading.grading.cert_extractor import CertExtractor, _image_candidates
from tcg_pregrading.models.card import EbayListing


def _make_message(text: str) -> anthropic.types.Message:
    block = MagicMock()
    block.type = "text"
    block.text = text
    msg = MagicMock(spec=anthropic.types.Message)
    msg.content = [block]
    return msg


def _make_client(response_text: str) -> MagicMock:
    client = MagicMock(spec=anthropic.AsyncAnthropic)
    client.messages = MagicMock()
    client.messages.create = AsyncMock(return_value=_make_message(response_text))
    return client


@pytest.fixture
def extractor_with_cert() -> CertExtractor:
    client = _make_client(
        '{"cert_number": "12345678", "confidence": "high", "reasoning": "visible"}'
    )
    return CertExtractor(client=client)


@pytest.fixture
def extractor_no_cert() -> CertExtractor:
    client = _make_client(
        '{"cert_number": null, "confidence": "none", "reasoning": "not visible"}'
    )
    return CertExtractor(client=client)


async def test_extract_cert_happy_path(
    extractor_with_cert: CertExtractor, sample_listing: EbayListing
) -> None:
    result = await extractor_with_cert.extract_cert(sample_listing)
    assert result.cert_number == "12345678"
    assert result.confidence == "high"
    assert result.item_id == "item_001"


async def test_extract_cert_no_cert(
    extractor_no_cert: CertExtractor, sample_listing: EbayListing
) -> None:
    result = await extractor_no_cert.extract_cert(sample_listing)
    assert result.cert_number is None
    assert result.confidence == "none"


async def test_extract_cert_json_parse_failure(sample_listing: EbayListing) -> None:
    client = _make_client("I cannot determine the cert number from this image.")
    extractor = CertExtractor(client=client)
    result = await extractor.extract_cert(sample_listing)
    assert result.cert_number is None
    assert result.confidence == "none"


async def test_extract_cert_api_error_does_not_raise(
    sample_listing: EbayListing,
) -> None:
    client = MagicMock(spec=anthropic.AsyncAnthropic)
    client.messages = MagicMock()
    client.messages.create = AsyncMock(
        side_effect=anthropic.APIConnectionError(request=MagicMock())
    )
    extractor = CertExtractor(client=client)
    result = await extractor.extract_cert(sample_listing)
    assert result.cert_number is None
    assert result.confidence == "none"


async def test_extract_cert_tries_additional_images_first(
    sample_listing: EbayListing,
) -> None:
    responses = [
        _make_message(
            '{"cert_number": null, "confidence": "none", "reasoning": "blurry"}'
        ),
        _make_message(
            '{"cert_number": "99887766", "confidence": "medium",'
            ' "reasoning": "partial"}'
        ),
    ]
    client = MagicMock(spec=anthropic.AsyncAnthropic)
    client.messages = MagicMock()
    client.messages.create = AsyncMock(side_effect=responses)
    extractor = CertExtractor(client=client)

    result = await extractor.extract_cert(sample_listing)
    assert result.cert_number == "99887766"
    assert client.messages.create.call_count == 2


async def test_extract_cert_no_images() -> None:
    client = _make_client("{}")
    extractor = CertExtractor(client=client)
    listing = EbayListing(item_id="empty", title="no images")
    result = await extractor.extract_cert(listing)
    assert result.cert_number is None
    client.messages.create.assert_not_called()


def test_image_candidates_order() -> None:
    listing = EbayListing(
        item_id="x",
        title="t",
        image_url="http://primary.jpg",
        additional_images=["http://add1.jpg", "http://add2.jpg"],
    )
    candidates = _image_candidates(listing)
    assert candidates[0] == "http://add1.jpg"
    assert "http://primary.jpg" in candidates
    assert "http://add2.jpg" in candidates


def test_image_candidates_deduplicates() -> None:
    listing = EbayListing(
        item_id="x",
        title="t",
        image_url="http://same.jpg",
        additional_images=["http://same.jpg"],
    )
    candidates = _image_candidates(listing)
    assert candidates.count("http://same.jpg") == 1
