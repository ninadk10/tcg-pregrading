"""Unit tests for src/tcg_pregrading/cv/analyzer.py.

All tests use synthetic numpy images — no disk I/O required.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from tcg_pregrading.cv.analyzer import (
    CardAnalyzer,
    _centering_to_grade,
    _edge_cleanliness,
    _harris_tip_score,
    _measure_centering,
    _order_points,
    _score_corners,
    _score_edges,
    _score_surface,
)
from tcg_pregrading.cv.features import CVFeatures

# ── Helpers ───────────────────────────────────────────────────────────────────


def _blank(h: int = 200, w: int = 150, color: int = 180) -> np.ndarray:
    """Return a solid grey BGR image."""
    return np.full((h, w, 3), color, dtype=np.uint8)


def _card_in_background(
    bg_h: int = 300,
    bg_w: int = 220,
    card_h: int = 200,
    card_w: int = 140,
    card_color: int = 100,
    bg_color: int = 240,
    offset_x: int = 0,
    offset_y: int = 0,
) -> np.ndarray:
    """Synthetic image: a dark rectangle (card) on a light background (slab)."""
    img = np.full((bg_h, bg_w, 3), bg_color, dtype=np.uint8)
    x0 = (bg_w - card_w) // 2 + offset_x
    y0 = (bg_h - card_h) // 2 + offset_y
    x1 = x0 + card_w
    y1 = y0 + card_h
    img[y0:y1, x0:x1] = card_color
    return img


# ── _order_points ─────────────────────────────────────────────────────────────


def test_order_points_returns_tl_tr_br_bl() -> None:
    pts = np.array([[10, 10], [110, 10], [110, 160], [10, 160]], dtype=np.float32)
    ordered = _order_points(pts)
    assert tuple(ordered[0]) == (10.0, 10.0)  # TL
    assert tuple(ordered[1]) == (110.0, 10.0)  # TR
    assert tuple(ordered[2]) == (110.0, 160.0)  # BR
    assert tuple(ordered[3]) == (10.0, 160.0)  # BL


# ── _centering_to_grade ───────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "ratio,expected",
    [
        (0.50, 10.0),
        (0.55, 10.0),
        (0.56, 9.0),
        (0.60, 9.0),
        (0.61, 8.0),
        (0.70, 7.0),
        (0.75, 6.0),
        (0.80, 5.0),
        (0.95, 2.0),
        (0.99, 1.0),
    ],
)
def test_centering_to_grade(ratio: float, expected: float) -> None:
    assert _centering_to_grade(ratio) == expected


# ── _measure_centering ────────────────────────────────────────────────────────


def test_measure_centering_perfect_centre() -> None:
    img = _card_in_background(300, 220, 200, 140)
    import cv2

    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    edges = cv2.Canny(gray, 30, 120)
    contours, _ = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    largest = max(contours, key=cv2.contourArea)
    peri = cv2.arcLength(largest, True)
    quad = cv2.approxPolyDP(largest, 0.02 * peri, True)

    h_ratio, v_ratio = _measure_centering(img, quad)
    # Perfect centering → both ratios close to 0.5
    assert h_ratio == pytest.approx(0.5, abs=0.1)
    assert v_ratio == pytest.approx(0.5, abs=0.1)


def test_measure_centering_offset_card() -> None:
    # Card shifted right by 20 px → h_ratio > 0.5
    img = _card_in_background(300, 220, 200, 140, offset_x=20)
    import cv2

    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    edges = cv2.Canny(gray, 30, 120)
    contours, _ = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    largest = max(contours, key=cv2.contourArea)
    peri = cv2.arcLength(largest, True)
    quad = cv2.approxPolyDP(largest, 0.02 * peri, True)

    h_ratio, _ = _measure_centering(img, quad)
    assert h_ratio > 0.5


# ── _edge_cleanliness ─────────────────────────────────────────────────────────


def test_edge_cleanliness_uniform_strip_is_clean() -> None:
    strip = np.full((12, 200), 180.0)
    score = _edge_cleanliness(strip)
    assert score == pytest.approx(1.0)


def test_edge_cleanliness_noisy_strip_is_worn() -> None:
    rng = np.random.default_rng(42)
    strip = rng.uniform(0, 255, (12, 200)).astype(np.float32)
    score = _edge_cleanliness(strip)
    assert score < 0.5


# ── _harris_tip_score ─────────────────────────────────────────────────────────


def test_harris_tip_score_sharp_corner() -> None:
    # Construct a patch with a sharp L-shaped corner at (0, 0)
    patch = np.zeros((40, 40), dtype=np.float32)
    patch[:, 0] = 255.0  # vertical edge
    patch[0, :] = 255.0  # horizontal edge
    score = _harris_tip_score(patch, (0, 0))
    assert score > 0.0  # should detect a corner response


def test_harris_tip_score_empty_patch_returns_zero() -> None:
    empty = np.zeros((0, 0), dtype=np.float32)
    assert _harris_tip_score(empty, (0, 0)) == 0.0


# ── _score_corners ────────────────────────────────────────────────────────────


def test_score_corners_returns_four_values() -> None:
    img = _blank(200, 150)
    scores = _score_corners(img, 40)
    assert len(scores) == 4
    assert all(0.0 <= s <= 1.0 for s in scores)


# ── _score_edges ──────────────────────────────────────────────────────────────


def test_score_edges_uniform_image_scores_high() -> None:
    img = np.full((200, 150, 3), 128, dtype=np.uint8)
    scores = _score_edges(img, 12)
    assert len(scores) == 4
    assert all(s > 0.8 for s in scores), scores


def test_score_edges_noisy_edges_score_lower() -> None:
    rng = np.random.default_rng(0)
    img = rng.integers(0, 256, (200, 150, 3), dtype=np.uint8)
    scores = _score_edges(img, 12)
    assert any(s < 0.8 for s in scores)


# ── _score_surface ────────────────────────────────────────────────────────────


def test_score_surface_smooth_image_scores_high() -> None:
    img = np.full((200, 150, 3), 180, dtype=np.uint8)
    score = _score_surface(img)
    assert score >= 9.0


def test_score_surface_noisy_image_scores_lower() -> None:
    rng = np.random.default_rng(1)
    img = rng.integers(0, 256, (200, 150, 3), dtype=np.uint8)
    score = _score_surface(img)
    assert score < 5.0


# ── CardAnalyzer.analyze_array ────────────────────────────────────────────────


def test_analyze_array_detects_card_and_returns_features() -> None:
    img = _card_in_background()
    analyzer = CardAnalyzer()
    result = analyzer.analyze_array(Path("synthetic.jpg"), img)
    assert isinstance(result, CVFeatures)
    assert result.card_detected is True
    assert 0.0 <= result.overall_cv_score <= 10.0
    assert len(result.corner_scores) == 4
    assert len(result.edge_scores) == 4


def test_analyze_array_centered_card_scores_high_centering() -> None:
    img = _card_in_background(300, 220, 200, 140)
    result = CardAnalyzer().analyze_array(Path("centred.jpg"), img)
    if result.card_detected:
        assert result.centering_score >= 8.0


def test_analyze_array_off_centre_card_scores_lower_centering() -> None:
    centred = CardAnalyzer().analyze_array(
        Path("c.jpg"), _card_in_background(300, 220, 200, 140, offset_x=0)
    )
    shifted = CardAnalyzer().analyze_array(
        Path("s.jpg"), _card_in_background(300, 220, 200, 140, offset_x=40)
    )
    if centred.card_detected and shifted.card_detected:
        assert shifted.centering_score <= centred.centering_score


def test_analyze_file_missing_returns_not_detected(tmp_path: Path) -> None:
    result = CardAnalyzer().analyze(tmp_path / "nonexistent.jpg")
    assert result.card_detected is False


def test_analyze_array_blank_image_returns_not_detected() -> None:
    # A completely uniform image has no contours
    img = np.full((200, 150, 3), 128, dtype=np.uint8)
    result = CardAnalyzer().analyze_array(Path("blank.jpg"), img)
    assert result.card_detected is False
