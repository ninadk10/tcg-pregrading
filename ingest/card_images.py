"""Async batch image downloader for graded card listings."""

from __future__ import annotations

import asyncio
import hashlib
from pathlib import Path

import httpx

from tcg_pregrading.models.card import GradedCard, ImageDownloadResult
from tcg_pregrading.utils.logging import get_logger

logger = get_logger(__name__)


async def download_image(
    client: httpx.AsyncClient,
    url: str,
    save_dir: Path,
    grade: int,
) -> ImageDownloadResult:
    """Download url to save_dir/{grade}/{md5(url)}.jpg."""
    try:
        response = await client.get(url, timeout=15.0)
        response.raise_for_status()
        file_hash = hashlib.md5(url.encode()).hexdigest()
        dest = save_dir / str(grade) / f"{file_hash}.jpg"
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(response.content)
        logger.debug("Saved %s → %s", url, dest)
        return ImageDownloadResult(url=url, local_path=dest, status="ok")
    except Exception as exc:
        logger.warning("Download failed for %s: %s", url, exc)
        return ImageDownloadResult(url=url, local_path=None, status=str(exc))


async def batch_download(
    cards: list[GradedCard],
    save_dir: Path,
    concurrency: int = 20,
) -> list[ImageDownloadResult]:
    """Download images for all cards concurrently into save_dir/{grade}/."""
    semaphore = asyncio.Semaphore(concurrency)

    async with httpx.AsyncClient() as client:

        async def _bounded(card: GradedCard) -> ImageDownloadResult:
            async with semaphore:
                return await download_image(
                    client, card.image_url, save_dir, card.grade
                )

        return list(await asyncio.gather(*[_bounded(c) for c in cards]))
