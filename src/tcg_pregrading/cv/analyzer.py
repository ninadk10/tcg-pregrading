"""CardAnalyzer: OpenCV-based feature extraction from PSA slab images.

Pipeline per image:
  1. Detect the largest quadrilateral contour (the card/slab boundary).
  2. Perspective-correct to a flat card view.
  3. Measure centering (card centre vs. image centre).
  4. Score each corner (Harris sharpness at the corner tip).
  5. Score each edge strip (brightness deviation = whitening/wear).
  6. Score surface (Laplacian variance — proxy for scratches/haze).
  7. Combine into overall_cv_score with PSA-aligned weights.
"""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

from tcg_pregrading.cv.features import CVFeatures
from tcg_pregrading.utils.logging import get_logger

logger = get_logger(__name__)

# ── Tunable constants ─────────────────────────────────────────────────────────
_CORNER_PX = 40  # size of corner patch in pixels
_EDGE_PX = 12  # width of edge strip in pixels
_MIN_AREA_FRAC = 0.05  # contour must cover at least 5 % of image area
_WARP_W, _WARP_H = 400, 560  # normalised card dimensions after warp


class CardAnalyzer:
    """Extract CVFeatures from a card slab image file or numpy array."""

    def analyze(self, image_path: Path) -> CVFeatures:
        """Load image from disk and run full CV analysis."""
        img = cv2.imread(str(image_path))
        if img is None:
            logger.warning("Could not read image: %s", image_path)
            return CVFeatures(image_path=image_path, card_detected=False)
        return self._run(image_path, img)

    def analyze_array(self, image_path: Path, img: np.ndarray) -> CVFeatures:
        """Analyse a pre-loaded BGR image array (useful for testing)."""
        return self._run(image_path, img)

    def _run(self, image_path: Path, img: np.ndarray) -> CVFeatures:
        quad = _detect_card_quad(img)
        if quad is None:
            logger.debug("No card quad detected in %s", image_path.name)
            return CVFeatures(image_path=image_path, card_detected=False)

        centering_h, centering_v = _measure_centering(img, quad)
        warped = _warp_card(img, quad, _WARP_W, _WARP_H)

        corner_scores = _score_corners(warped, _CORNER_PX)
        edge_scores = _score_edges(warped, _EDGE_PX)
        surface_score = _score_surface(warped)

        centering_score = _centering_to_grade(max(centering_h, centering_v))
        corner_score = float(np.mean(corner_scores)) * 10.0
        edge_score = float(np.mean(edge_scores)) * 10.0

        overall = (
            0.20 * centering_score
            + 0.45 * corner_score
            + 0.20 * edge_score
            + 0.15 * surface_score
        )

        return CVFeatures(
            image_path=image_path,
            card_detected=True,
            centering_h=centering_h,
            centering_v=centering_v,
            corner_scores=corner_scores,
            edge_scores=edge_scores,
            centering_score=round(centering_score, 2),
            corner_score=round(corner_score, 2),
            edge_score=round(edge_score, 2),
            surface_score=round(surface_score, 2),
            overall_cv_score=round(min(10.0, max(0.0, overall)), 2),
        )


# ── Detection ─────────────────────────────────────────────────────────────────


def _detect_card_quad(img: np.ndarray) -> np.ndarray | None:
    """Return the largest quadrilateral contour or None if not found."""
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    blurred = cv2.GaussianBlur(gray, (5, 5), 0)
    edges = cv2.Canny(blurred, 30, 120)

    kernel = np.ones((3, 3), np.uint8)
    edges = cv2.dilate(edges, kernel, iterations=2)

    contours, _ = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        return None

    img_area = img.shape[0] * img.shape[1]
    best: np.ndarray | None = None
    best_area = 0.0

    for cnt in contours:
        area = cv2.contourArea(cnt)
        if area < img_area * _MIN_AREA_FRAC:
            continue
        peri = cv2.arcLength(cnt, True)
        approx = cv2.approxPolyDP(cnt, 0.02 * peri, True)
        if len(approx) == 4 and area > best_area:
            best = approx
            best_area = area

    return best


# ── Centering ─────────────────────────────────────────────────────────────────


def _measure_centering(img: np.ndarray, quad: np.ndarray) -> tuple[float, float]:
    """Return (h_ratio, v_ratio): 0.5 = perfect centre, 1.0 = worst."""
    h, w = img.shape[:2]
    x, y, rw, rh = cv2.boundingRect(quad)

    left = x
    right = w - (x + rw)
    top = y
    bottom = h - (y + rh)

    h_total = left + right
    v_total = top + bottom

    h_ratio = max(left, right) / h_total if h_total > 4 else 0.5
    v_ratio = max(top, bottom) / v_total if v_total > 4 else 0.5

    return float(np.clip(h_ratio, 0.5, 1.0)), float(np.clip(v_ratio, 0.5, 1.0))


def _centering_to_grade(ratio: float) -> float:
    """Map worst-axis centering ratio to PSA 1–10 grade.

    PSA centering thresholds (front):
      10: ≤ 55/45  →  ratio ≤ 0.55
       9: ≤ 60/40  →  ratio ≤ 0.60
       8: ≤ 65/35  →  ratio ≤ 0.65
       7: ≤ 70/30  →  ratio ≤ 0.70
       6: ≤ 75/25  →  ratio ≤ 0.75
    """
    thresholds = [
        (0.55, 10.0),
        (0.60, 9.0),
        (0.65, 8.0),
        (0.70, 7.0),
        (0.75, 6.0),
        (0.80, 5.0),
        (0.85, 4.0),
        (0.90, 3.0),
        (0.95, 2.0),
    ]
    for threshold, grade in thresholds:
        if ratio <= threshold:
            return grade
    return 1.0


# ── Warp ──────────────────────────────────────────────────────────────────────


def _warp_card(img: np.ndarray, quad: np.ndarray, out_w: int, out_h: int) -> np.ndarray:
    """Perspective-correct the quad to a flat out_w × out_h rectangle."""
    pts = quad.reshape(4, 2).astype(np.float32)
    pts = _order_points(pts)
    dst = np.array(
        [[0, 0], [out_w - 1, 0], [out_w - 1, out_h - 1], [0, out_h - 1]],
        dtype=np.float32,
    )
    transform = cv2.getPerspectiveTransform(pts, dst)
    return cv2.warpPerspective(img, transform, (out_w, out_h))


def _order_points(pts: np.ndarray) -> np.ndarray:
    """Order quad points: TL, TR, BR, BL."""
    rect = np.zeros((4, 2), dtype=np.float32)
    s = pts.sum(axis=1)
    rect[0] = pts[np.argmin(s)]  # TL: smallest sum
    rect[2] = pts[np.argmax(s)]  # BR: largest sum
    diff = np.diff(pts, axis=1)
    rect[1] = pts[np.argmin(diff)]  # TR: smallest diff
    rect[3] = pts[np.argmax(diff)]  # BL: largest diff
    return rect


# ── Corners ───────────────────────────────────────────────────────────────────


def _score_corners(img: np.ndarray, size: int) -> list[float]:
    """Score each corner [TL, TR, BL, BR] from 0 (worn) to 1 (sharp).

    Uses Harris corner response at the extreme corner of each patch.
    A sharp card corner produces a strong Harris response near the tip.
    """
    h, w = img.shape[:2]
    size = min(size, h // 4, w // 4)
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY).astype(np.float32)

    patches = [
        (gray[:size, :size], (0, 0)),  # TL — tip at (0, 0)
        (gray[:size, w - size :], (0, size)),  # TR — tip at (0, end)
        (gray[h - size :, :size], (size, 0)),  # BL — tip at (end, 0)
        (gray[h - size :, w - size :], (size, size)),  # BR — tip at (end, end)
    ]

    scores = []
    for patch, tip in patches:
        scores.append(_harris_tip_score(patch, tip))
    return scores


def _harris_tip_score(patch: np.ndarray, tip: tuple[int, int]) -> float:
    """Return normalised Harris response near the corner tip (0–1)."""
    if patch.size == 0:
        return 0.0
    harris = cv2.cornerHarris(patch, blockSize=2, ksize=3, k=0.04)
    harris = np.clip(harris, 0, None)  # ignore negative (flat/edge) responses

    # Measure response in the innermost quarter near the tip
    qh = max(patch.shape[0] // 4, 2)
    qw = max(patch.shape[1] // 4, 2)
    tr, tc = tip
    region = harris[
        max(tr - qh, 0) : min(tr + qh, patch.shape[0]),
        max(tc - qw, 0) : min(tc + qw, patch.shape[1]),
    ]
    peak = float(region.max()) if region.size > 0 else 0.0
    # Normalise: empirically strong corners reach ~1e6, worn corners ~1e4
    return float(np.clip(peak / 5e5, 0.0, 1.0))


# ── Edges ─────────────────────────────────────────────────────────────────────


def _score_edges(img: np.ndarray, strip_px: int) -> list[float]:
    """Score each edge [top, right, bottom, left] from 0 (worn) to 1 (clean).

    Worn/chipped edges show localised brightness spikes (whitening).
    Score = 1 − normalised std of brightness along the edge strip.
    """
    h, w = img.shape[:2]
    strip_px = min(strip_px, h // 8, w // 8)
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY).astype(np.float32)

    strips = [
        gray[:strip_px, :],  # top
        gray[:, w - strip_px :],  # right
        gray[h - strip_px :, :],  # bottom
        gray[:, :strip_px],  # left
    ]

    scores = []
    for strip in strips:
        scores.append(_edge_cleanliness(strip))
    return scores


def _edge_cleanliness(strip: np.ndarray) -> float:
    """0 = heavily worn (high brightness std), 1 = clean (low std)."""
    if strip.size == 0:
        return 0.5
    std = float(np.std(strip))
    # A pristine edge has low std (~10–20); a worn edge spikes to 60+
    return float(np.clip(1.0 - std / 60.0, 0.0, 1.0))


# ── Surface ───────────────────────────────────────────────────────────────────


def _score_surface(img: np.ndarray) -> float:
    """Score surface quality 0–10 via Laplacian variance.

    High variance → lots of fine texture/scratches → lower score.
    A clean, glossy surface has moderate variance; heavy scratching spikes it.
    """
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    lap_var = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    # Typical clean card: 200–800.  Heavy scratches: 1500+.
    score = 10.0 - np.clip((lap_var - 200.0) / 130.0, 0.0, 9.0)
    return round(float(score), 2)
