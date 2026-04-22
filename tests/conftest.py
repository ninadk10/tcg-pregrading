"""Shared pytest fixtures available to all tests."""

from collections.abc import Generator
from decimal import Decimal
from typing import Any

import pytest

from tcg_pregrading.config import Settings
from tcg_pregrading.models.card import EbayListing


@pytest.fixture(scope="session")
def test_settings() -> Settings:
    """Return a Settings instance configured for testing."""
    return Settings(
        env="test",
        log_level="DEBUG",
        data_dir="tests/fixtures/data",
    )


@pytest.fixture(autouse=True)
def reset_settings_cache() -> Generator[None, None, None]:
    """Clear the settings LRU cache between tests to avoid state leakage."""
    from tcg_pregrading.config import get_settings

    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture
def sample_listing() -> EbayListing:
    return EbayListing(
        item_id="item_001",
        title="PSA 10 One Piece Monkey D Luffy",
        price=Decimal("299.99"),
        currency="USD",
        image_url="https://i.ebayimg.com/images/g/abc/s-l1600.jpg",
        additional_images=["https://i.ebayimg.com/images/g/xyz/s-l1600.jpg"],
    )


@pytest.fixture
def sample_psa_raw() -> dict[str, Any]:
    return {
        "PSACert": {
            "CertNumber": "12345678",
            "CardGrade": "GEM MT 10",
            "GradeDescription": "GEM MT 10",
            "Subject": "Monkey D Luffy",
            "Year": "2023",
            "CardSet": "One Piece Card Game",
            "Variety": "",
            "IsQualifier": False,
        }
    }
