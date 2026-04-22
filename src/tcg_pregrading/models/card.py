"""Pydantic models for the ingest pipeline."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path
from typing import Any

from pydantic import BaseModel


class EbayListing(BaseModel):
    """Typed wrapper for a raw dict from ingest.fetch_listings()."""

    item_id: str
    title: str
    price: Decimal | None = None
    currency: str | None = None
    condition: str | None = None
    image_url: str | None = None
    additional_images: list[str] = []
    item_url: str | None = None
    seller: str | None = None
    country: str | None = None


class CertExtractionResult(BaseModel):
    """Output of the Claude vision cert extraction step."""

    item_id: str
    cert_number: str | None
    confidence: str  # "high" | "medium" | "low" | "none"
    raw_response: str
    image_url: str


class PSACardDetail(BaseModel):
    """Verified card data from the PSA public cert API."""

    cert_number: str
    grade: int
    grade_description: str
    card_name: str
    year: str | None = None
    set_name: str | None = None
    variety: str | None = None
    is_qualifier: bool = False
    psa_raw: dict[str, Any] = {}


class GradedCard(BaseModel):
    """Fully resolved card.

    Combines eBay listing, cert extraction result, and PSA verification.
    """

    item_id: str
    title: str
    price: Decimal | None
    cert_number: str
    grade: int
    grade_description: str
    card_name: str
    year: str | None
    set_name: str | None
    image_url: str
    local_image_path: Path | None = None
    extraction_confidence: str


class ImageDownloadResult(BaseModel):
    """Result of a single image download attempt."""

    url: str
    local_path: Path | None
    status: str  # "ok" or error message


class PipelineResult(BaseModel):
    """Summary of a complete GradingPipeline run."""

    total: int
    graded: int
    no_cert: int
    psa_not_found: int
    errors: int
    cards: list[GradedCard] = []
    failures: list[dict[str, str]] = []
