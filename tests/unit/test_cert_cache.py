"""Unit tests for grading/cert_cache.py."""

import json
from pathlib import Path

from tcg_pregrading.grading.cert_cache import CertCache
from tcg_pregrading.models.card import PSACardDetail


def _detail(cert: str = "12345678") -> PSACardDetail:
    return PSACardDetail(
        cert_number=cert,
        grade=10,
        grade_description="GEM MT 10",
        card_name="Luffy",
        year="2023",
        set_name="One Piece",
    )


async def test_get_returns_none_on_miss(tmp_path: Path) -> None:
    cache = CertCache(tmp_path / "cache.json")
    assert cache.get("99999999") is None


async def test_set_then_get_roundtrip(tmp_path: Path) -> None:
    cache = CertCache(tmp_path / "cache.json")
    detail = _detail()
    await cache.set("12345678", detail)

    hit = cache.get("12345678")
    assert hit is not None
    assert hit.cert_number == "12345678"
    assert hit.grade == 10
    assert hit.card_name == "Luffy"


async def test_set_persists_to_disk(tmp_path: Path) -> None:
    path = tmp_path / "cache.json"
    cache = CertCache(path)
    await cache.set("12345678", _detail())

    assert path.exists()
    raw = json.loads(path.read_text())
    assert "12345678" in raw


async def test_new_instance_loads_from_disk(tmp_path: Path) -> None:
    path = tmp_path / "cache.json"
    c1 = CertCache(path)
    await c1.set("12345678", _detail())

    c2 = CertCache(path)
    hit = c2.get("12345678")
    assert hit is not None
    assert hit.grade == 10


async def test_corrupt_entry_returns_none(tmp_path: Path) -> None:
    path = tmp_path / "cache.json"
    path.write_text(json.dumps({"12345678": {"bad": "data"}}))

    cache = CertCache(path)
    assert cache.get("12345678") is None


async def test_corrupt_file_starts_empty(tmp_path: Path) -> None:
    path = tmp_path / "cache.json"
    path.write_text("not json {{{")

    cache = CertCache(path)
    assert cache.get("12345678") is None


async def test_multiple_certs_stored_independently(tmp_path: Path) -> None:
    path = tmp_path / "cache.json"
    cache = CertCache(path)
    await cache.set("11111111", _detail("11111111"))
    await cache.set("22222222", _detail("22222222"))

    assert cache.get("11111111") is not None
    assert cache.get("22222222") is not None
    assert cache.get("33333333") is None


async def test_creates_parent_directories(tmp_path: Path) -> None:
    path = tmp_path / "nested" / "dir" / "cache.json"
    cache = CertCache(path)
    await cache.set("12345678", _detail())
    assert path.exists()
