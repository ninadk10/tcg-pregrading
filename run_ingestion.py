"""Phase 1 ingestion: eBay fetch → cert extraction → PSA verify → image download."""

import asyncio
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

# Ensure src/ is importable when run from the project root
sys.path.insert(0, str(Path(__file__).parent / "src"))

from ingest.ingest import EbayTokenManager, fetch_listings  # noqa: E402

from tcg_pregrading.grading.pipeline import GradingPipeline  # noqa: E402
from tcg_pregrading.models.card import EbayListing  # noqa: E402

QUERY = "PSA 10 One Piece card"
MAX_ITEMS = 50
SAVE_DIR = Path("data/raw")
DOWNLOAD_IMAGES = True


async def main() -> None:
    """Run the full Phase 1 ingestion pipeline."""
    app_id = os.getenv("APP_ID")
    cert_id = os.getenv("CERT_ID")
    if not app_id or not cert_id:
        print("ERROR: APP_ID and CERT_ID must be set in .env")
        sys.exit(1)

    # ── Step 1: fetch eBay listings ──────────────────────────────────────────
    print(f"\nFetching up to {MAX_ITEMS} eBay listings for: '{QUERY}'")
    tm = EbayTokenManager(app_id, cert_id)
    raw = fetch_listings(tm, QUERY, max_items=MAX_ITEMS, use_cache=True)

    if not raw:
        print("No listings returned. Check your eBay credentials.")
        sys.exit(1)

    listings = [EbayListing(**item) for item in raw if item.get("item_id")]
    print(f"Loaded {len(listings)} valid listings\n")

    # ── Step 2: run the grading pipeline ────────────────────────────────────
    print(
        "Running grading pipeline" " (cert extraction → PSA verify → image download)..."
    )
    pipeline = GradingPipeline(psa_concurrency=2)
    result = await pipeline.run(
        listings,
        download_images=DOWNLOAD_IMAGES,
        save_dir=SAVE_DIR,
    )

    # ── Step 3: print summary ────────────────────────────────────────────────
    print("\n" + "=" * 60)
    print(f"  Total listings processed : {result.total}")
    print(f"  Successfully graded      : {result.graded}")
    print(f"  No cert found            : {result.no_cert}")
    print(f"  PSA cert not found       : {result.psa_not_found}")
    print(f"  Other errors             : {result.errors}")
    print("=" * 60)

    if result.cards:
        print("\nGraded cards:")
        for card in result.cards:
            img = card.local_image_path or "no image"
            print(
                f"  PSA {card.grade:>2} | {card.card_name or 'Unknown':<30} "
                f"| cert {card.cert_number} | ${card.price or '?':>8} | {img}"
            )

    if result.failures:
        print(f"\nFailures ({len(result.failures)}):")
        for f in result.failures[:10]:
            print(f"  [{f['stage']}] item {f['item_id']} — {f['reason']}")
        if len(result.failures) > 10:
            print(f"  ... and {len(result.failures) - 10} more")

    print(f"\nImages saved to: {SAVE_DIR.resolve()}")
    print("PSA cache saved to: cache/psa_certs.json\n")


if __name__ == "__main__":
    asyncio.run(main())
