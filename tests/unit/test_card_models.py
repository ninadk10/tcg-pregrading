"""Unit tests for src/tcg_pregrading/models/card.py."""

from decimal import Decimal
from pathlib import Path

from tcg_pregrading.models.card import (
    CertExtractionResult,
    EbayListing,
    GradedCard,
    ImageDownloadResult,
    PipelineResult,
    PSACardDetail,
)


def test_ebay_listing_minimal() -> None:
    listing = EbayListing(item_id="x", title="test")
    assert listing.price is None
    assert listing.additional_images == []


def test_ebay_listing_full(sample_listing: EbayListing) -> None:
    assert sample_listing.item_id == "item_001"
    assert sample_listing.price == Decimal("299.99")
    assert len(sample_listing.additional_images) == 1


def test_cert_extraction_result_none_cert() -> None:
    r = CertExtractionResult(
        item_id="x",
        cert_number=None,
        confidence="none",
        raw_response="",
        image_url="http://example.com/img.jpg",
    )
    assert r.cert_number is None
    assert r.confidence == "none"


def test_psa_card_detail_defaults() -> None:
    detail = PSACardDetail(
        cert_number="12345678",
        grade=10,
        grade_description="GEM MT 10",
        card_name="Luffy",
    )
    assert detail.year is None
    assert detail.set_name is None
    assert detail.is_qualifier is False
    assert detail.psa_raw == {}


def test_graded_card_local_image_path_default() -> None:
    card = GradedCard(
        item_id="x",
        title="test",
        price=None,
        cert_number="12345678",
        grade=10,
        grade_description="GEM MT 10",
        card_name="Luffy",
        year=None,
        set_name=None,
        image_url="http://example.com/img.jpg",
        extraction_confidence="high",
    )
    assert card.local_image_path is None


def test_graded_card_local_image_path_set() -> None:
    card = GradedCard(
        item_id="x",
        title="test",
        price=None,
        cert_number="12345678",
        grade=10,
        grade_description="GEM MT 10",
        card_name="Luffy",
        year=None,
        set_name=None,
        image_url="http://example.com/img.jpg",
        extraction_confidence="high",
        local_image_path=Path("data/raw/10/abc.jpg"),
    )
    assert card.local_image_path == Path("data/raw/10/abc.jpg")


def test_image_download_result_ok() -> None:
    r = ImageDownloadResult(
        url="http://x.com/a.jpg", local_path=Path("/tmp/a.jpg"), status="ok"
    )
    assert r.status == "ok"
    assert r.local_path is not None


def test_image_download_result_failure() -> None:
    r = ImageDownloadResult(url="http://x.com/a.jpg", local_path=None, status="timeout")
    assert r.local_path is None


def test_pipeline_result_defaults() -> None:
    r = PipelineResult(total=5, graded=3, no_cert=1, psa_not_found=1, errors=0)
    assert r.cards == []
    assert r.failures == []
