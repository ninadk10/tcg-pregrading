"""Orchestrate cert extraction → PSA verification → image download."""

from __future__ import annotations

import asyncio
import hashlib
from pathlib import Path

import httpx

from tcg_pregrading.grading.cert_cache import CertCache
from tcg_pregrading.grading.cert_extractor import CertExtractor
from tcg_pregrading.grading.psa_client import PSAClient
from tcg_pregrading.models.card import (
    EbayListing,
    GradedCard,
    PipelineResult,
)
from tcg_pregrading.utils.logging import get_logger

logger = get_logger(__name__)

_DEFAULT_SAVE_DIR = Path("data/raw")


class GradingPipeline:
    """Run the full ingest pipeline for a batch of eBay listings.

    Usage:
        pipeline = GradingPipeline()
        result = await pipeline.run(listings)
    """

    def __init__(
        self,
        extractor: CertExtractor | None = None,
        psa_client: PSAClient | None = None,
        cert_cache: CertCache | None = None,
        claude_concurrency: int = 10,
        psa_concurrency: int = 5,
    ) -> None:
        """Set up semaphores, extractor, PSA client, and cert cache."""
        self._extractor = extractor or CertExtractor()
        self._psa_client = psa_client
        self._cert_cache = cert_cache if cert_cache is not None else CertCache()
        self._claude_sem = asyncio.Semaphore(claude_concurrency)
        self._psa_sem = asyncio.Semaphore(psa_concurrency)

    async def run(
        self,
        listings: list[EbayListing],
        download_images: bool = True,
        save_dir: Path = _DEFAULT_SAVE_DIR,
    ) -> PipelineResult:
        """Process all listings concurrently. Returns a PipelineResult."""
        cards: list[GradedCard] = []
        failures: list[dict[str, str]] = []

        psa = self._psa_client or PSAClient()
        async with psa as psa_client:
            async with httpx.AsyncClient(timeout=15.0) as http:
                tasks = [
                    self._process_one(
                        listing, psa_client, http, download_images, save_dir
                    )
                    for listing in listings
                ]
                results = await asyncio.gather(*tasks)

        for item in results:
            if isinstance(item, GradedCard):
                cards.append(item)
            elif isinstance(item, dict):
                failures.append(item)

        no_cert = sum(1 for f in failures if f.get("stage") == "cert_extraction")
        psa_not_found = sum(1 for f in failures if f.get("stage") == "psa_lookup")
        errors = len(failures) - no_cert - psa_not_found

        return PipelineResult(
            total=len(listings),
            graded=len(cards),
            no_cert=no_cert,
            psa_not_found=psa_not_found,
            errors=errors,
            cards=cards,
            failures=failures,
        )

    async def _process_one(
        self,
        listing: EbayListing,
        psa_client: PSAClient,
        http: httpx.AsyncClient,
        download_images: bool,
        save_dir: Path,
    ) -> GradedCard | dict[str, str]:
        """Full pipeline for a single listing. Never raises."""
        try:
            # Step 1: cert extraction
            async with self._claude_sem:
                extraction = await self._extractor.extract_cert(listing)

            if extraction.cert_number is None:
                logger.info("No cert found for item %s", listing.item_id)
                return {
                    "item_id": listing.item_id,
                    "stage": "cert_extraction",
                    "reason": f"no_cert_found (confidence={extraction.confidence})",
                }

            # Step 2: PSA verification (cache-first)
            psa_detail = self._cert_cache.get(extraction.cert_number)
            if psa_detail is not None:
                logger.debug("PSA cache hit for cert %s", extraction.cert_number)
            else:
                async with self._psa_sem:
                    psa_detail = await psa_client.get_cert(extraction.cert_number)
                if psa_detail is not None:
                    await self._cert_cache.set(extraction.cert_number, psa_detail)

            if psa_detail is None:
                return {
                    "item_id": listing.item_id,
                    "stage": "psa_lookup",
                    "reason": f"cert {extraction.cert_number} not found in PSA",
                }

            image_url = extraction.image_url or listing.image_url or ""
            card = GradedCard(
                item_id=listing.item_id,
                title=listing.title,
                price=listing.price,
                cert_number=psa_detail.cert_number,
                grade=psa_detail.grade,
                grade_description=psa_detail.grade_description,
                card_name=psa_detail.card_name,
                year=psa_detail.year,
                set_name=psa_detail.set_name,
                image_url=image_url,
                extraction_confidence=extraction.confidence,
            )

            # Step 3: image download
            if download_images and image_url:
                card.local_image_path = await _download_image(
                    http, image_url, save_dir, psa_detail.grade
                )

            return card

        except Exception as exc:
            logger.exception("Unexpected error for item %s", listing.item_id)
            return {
                "item_id": listing.item_id,
                "stage": "unknown",
                "reason": str(exc),
            }


async def _download_image(
    client: httpx.AsyncClient,
    url: str,
    save_dir: Path,
    grade: int,
) -> Path | None:
    """Download url to save_dir/{grade}/{md5(url)}.jpg. Returns path or None."""
    try:
        response = await client.get(url)
        response.raise_for_status()
        file_hash = hashlib.md5(url.encode()).hexdigest()
        dest = save_dir / str(grade) / f"{file_hash}.jpg"
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(response.content)
        return dest
    except Exception as exc:
        logger.warning("Image download failed for %s: %s", url, exc)
        return None
