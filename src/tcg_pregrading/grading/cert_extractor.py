"""Extract PSA cert numbers from card slab images using Claude vision."""

from __future__ import annotations

import json
import re

import anthropic

from tcg_pregrading.config import get_settings
from tcg_pregrading.models.card import CertExtractionResult, EbayListing
from tcg_pregrading.utils.logging import get_logger

logger = get_logger(__name__)

_SYSTEM_PROMPT = (
    "You are a TCG card authentication specialist. Examine the image of a "
    "PSA-graded card slab and extract the PSA certification number from the label.\n\n"
    "The cert number is printed on the PSA label — it is an 8 or 9 digit number "
    "(e.g. 12345678 or 123456789).\n\n"
    "Respond ONLY with valid JSON using this exact schema:\n"
    '{"cert_number": "12345678", "confidence": "high", "reasoning": "one sentence"}\n\n'
    "Use null for cert_number when no PSA cert label is visible.\n"
    'confidence must be one of: "high", "medium", "low", "none".'
)

_JSON_RE = re.compile(r"\{.*?\}", re.DOTALL)


class CertExtractor:
    """Uses Claude vision to extract PSA cert numbers from eBay listing images.

    Pass a pre-built AsyncAnthropic client for testing; otherwise one is created
    from ANTHROPIC_API_KEY in settings.
    """

    def __init__(self, client: anthropic.AsyncAnthropic | None = None) -> None:
        """Initialise; creates AsyncAnthropic from settings if no client given."""
        settings = get_settings()
        if client is not None:
            self._client = client
        else:
            if settings.anthropic_api_key is None:
                raise ValueError("ANTHROPIC_API_KEY is not set")
            self._client = anthropic.AsyncAnthropic(
                api_key=settings.anthropic_api_key.get_secret_value()
            )

    async def extract_cert(self, listing: EbayListing) -> CertExtractionResult:
        """Try each image for the listing until a cert is found or all exhausted.

        Never raises — returns cert_number=None on any failure.
        """
        candidates = _image_candidates(listing)
        if not candidates:
            return CertExtractionResult(
                item_id=listing.item_id,
                cert_number=None,
                confidence="none",
                raw_response="no images in listing",
                image_url="",
            )

        last: CertExtractionResult | None = None
        for url in candidates:
            last = await self._extract_from_url(listing.item_id, url)
            if last.confidence != "none":
                return last

        # All images exhausted with no cert found — return last attempt
        assert last is not None  # candidates is non-empty here
        return last

    async def _extract_from_url(
        self, item_id: str, image_url: str
    ) -> CertExtractionResult:
        """Send one image URL to Claude and parse the result."""
        try:
            message = await self._client.messages.create(
                model="claude-sonnet-4-6",
                max_tokens=256,
                system=_SYSTEM_PROMPT,
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "image",
                                "source": {"type": "url", "url": image_url},
                            },
                            {
                                "type": "text",
                                "text": "Extract the PSA cert number from this image.",
                            },
                        ],
                    }
                ],
            )
            return _parse_response(item_id, image_url, message)
        except Exception as exc:
            logger.warning("Claude API error for item %s: %s", item_id, exc)
            return CertExtractionResult(
                item_id=item_id,
                cert_number=None,
                confidence="none",
                raw_response=str(exc),
                image_url=image_url,
            )


def _image_candidates(listing: EbayListing) -> list[str]:
    """Return image URLs in priority order: additional images first, then primary."""
    candidates: list[str] = []
    if listing.additional_images:
        candidates.append(listing.additional_images[0])
    if listing.image_url:
        candidates.append(listing.image_url)
    candidates.extend(listing.additional_images[1:])
    # Deduplicate while preserving order
    seen: set[str] = set()
    result: list[str] = []
    for u in candidates:
        if u not in seen:
            seen.add(u)
            result.append(u)
    return result


def _parse_response(
    item_id: str,
    image_url: str,
    message: anthropic.types.Message,
) -> CertExtractionResult:
    """Parse Claude's text block into a CertExtractionResult."""
    raw = ""
    for block in message.content:
        if block.type == "text":
            raw = block.text
            break

    match = _JSON_RE.search(raw)
    if match:
        try:
            data = json.loads(match.group())
            return CertExtractionResult(
                item_id=item_id,
                cert_number=data.get("cert_number"),
                confidence=data.get("confidence", "none"),
                raw_response=raw,
                image_url=image_url,
            )
        except json.JSONDecodeError:
            pass

    logger.debug("Could not parse JSON from Claude response: %s", raw[:200])
    return CertExtractionResult(
        item_id=item_id,
        cert_number=None,
        confidence="none",
        raw_response=raw,
        image_url=image_url,
    )
