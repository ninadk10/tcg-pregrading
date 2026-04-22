import base64
import hashlib
import json
import os
import time
from pathlib import Path
from typing import Any

import requests
from dotenv import load_dotenv

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

CACHE_DIR = Path("cache")


load_dotenv()  # loads variables from .env into os.environ

APP_ID = os.getenv("APP_ID")
CERT_ID = os.getenv("CERT_ID")

# Fail fast if secrets are missing rather than getting a cryptic auth error later
if not APP_ID or not CERT_ID:
    raise OSError("EBAY_APP_ID and EBAY_CERT_ID must be set in your .env file")

# ---------------------------------------------------------------------------
# Token Manager
# ---------------------------------------------------------------------------


class EbayTokenManager:
    """Fetches and caches an eBay OAuth application token, refreshing as needed."""

    def __init__(self, app_id: str, cert_id: str) -> None:
        """Store eBay API credentials and initialise the token cache."""
        self.app_id = app_id
        self.cert_id = cert_id
        self._token: str | None = None
        self._expiry: float = 0

    def get_token(self) -> str:
        """Return a valid access token, refreshing automatically if near expiry."""
        if time.time() > self._expiry - 300:  # refresh 5 min before expiry
            self._refresh()
        return self._token  # type: ignore[return-value]

    def _refresh(self) -> None:
        credentials = base64.b64encode(
            f"{self.app_id}:{self.cert_id}".encode()
        ).decode()
        response = requests.post(
            "https://api.ebay.com/identity/v1/oauth2/token",
            headers={
                "Authorization": f"Basic {credentials}",
                "Content-Type": "application/x-www-form-urlencoded",
            },
            data={
                "grant_type": "client_credentials",
                "scope": "https://api.ebay.com/oauth/api_scope",
            },
        )
        response.raise_for_status()
        data = response.json()
        self._token = data["access_token"]
        self._expiry = time.time() + data["expires_in"]
        print(f"Token refreshed. Expires in {data['expires_in']}s")


# ---------------------------------------------------------------------------
# Cache
# ---------------------------------------------------------------------------


def _cache_path(query: str, max_items: int) -> Path:
    """Generate a deterministic cache file path from the query and item limit."""
    key = hashlib.md5(f"{query}:{max_items}".encode()).hexdigest()[:10]
    CACHE_DIR.mkdir(exist_ok=True)
    return CACHE_DIR / f"{key}.json"


def _load_cache(query: str, max_items: int) -> list[dict[str, Any]] | None:
    path = _cache_path(query, max_items)
    if path.exists():
        print(f"Cache hit — loading from {path}")
        result: list[dict[str, Any]] = json.loads(path.read_text())
        return result
    return None


def _save_cache(query: str, max_items: int, data: list[dict[str, Any]]) -> None:
    path = _cache_path(query, max_items)
    path.write_text(json.dumps(data, indent=2))
    print(f"Cached {len(data)} results to {path}")


# ---------------------------------------------------------------------------
# eBay API
# ---------------------------------------------------------------------------


def _search_page(
    token_manager: EbayTokenManager, query: str, limit: int, offset: int
) -> dict[str, Any]:
    """Fetch a single page of eBay search results."""
    response = requests.get(
        "https://api.ebay.com/buy/browse/v1/item_summary/search",
        headers={
            "Authorization": f"Bearer {token_manager.get_token()}",
            "X-EBAY-C-MARKETPLACE-ID": "EBAY_US",
            "Accept": "application/json",
            "Accept-Encoding": "gzip",
        },
        params={
            "q": query,
            "filter": "buyingOptions:{FIXED_PRICE},conditions:{USED}",
            "limit": str(limit),
            "offset": str(offset),
            "fieldgroups": "EXTENDED",
            "sort": "endingSoonest",
        },
    )
    if not response.ok:
        print(f"eBay error {response.status_code}: {response.text}")
        response.raise_for_status()
    result: dict[str, Any] = response.json()
    return result


def _extract_listing(item: dict[str, Any]) -> dict[str, Any]:
    """Normalise a raw eBay item summary into the fields we care about."""
    return {
        "item_id": item.get("itemId"),
        "title": item.get("title", ""),
        "price": item.get("price", {}).get("value"),
        "currency": item.get("price", {}).get("currency"),
        "condition": item.get("condition"),
        "image_url": item.get("image", {}).get("imageUrl"),
        "additional_images": [
            img["imageUrl"] for img in item.get("additionalImages", [])
        ],
        "item_url": item.get("itemWebUrl"),
        "seller": item.get("seller", {}).get("username"),
        "country": item.get("itemLocation", {}).get("country"),
    }


def fetch_listings(
    token_manager: EbayTokenManager,
    query: str,
    max_items: int = 2000,
    use_cache: bool = True,
) -> list[dict[str, Any]]:
    """Fetch all eBay listings for a query, paginating up to max_items.

    Results are cached locally so repeat calls skip the API entirely.
    """
    if use_cache:
        cached = _load_cache(query, max_items)
        if cached is not None:
            return cached

    all_items: list[dict[str, Any]] = []
    limit = 200  # eBay max per page

    for offset in range(0, max_items, limit):
        print(f"Fetching offset {offset}...")
        data = _search_page(token_manager, query, limit=limit, offset=offset)
        items = data.get("itemSummaries", [])

        if not items:
            break

        all_items.extend(_extract_listing(i) for i in items)

        if offset + limit >= data.get("total", 0):
            break

        time.sleep(0.5)

    print(f"Fetched {len(all_items)} listings")

    if use_cache:
        _save_cache(query, max_items, all_items)

    return all_items


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    token_mgr = EbayTokenManager(APP_ID, CERT_ID)

    listings = fetch_listings(
        token_mgr,
        query="PSA 10 Blue-Eyes White Dragon yugioh",
        max_items=200,
        use_cache=True,
    )

    for listing in listings[:5]:
        print(f"  {listing['title']} | {listing['price']} {listing['currency']}")
