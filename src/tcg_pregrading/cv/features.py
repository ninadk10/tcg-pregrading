"""CVFeatures dataclass — output of the CV Rules Layer analysis."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class CVFeatures:
    """All CV-derived features for a single card slab image.

    Sub-scores follow PSA's 1-10 scale. ``overall_cv_score`` is a
    weighted combination used as input to the downstream ensemble.
    """

    image_path: Path
    card_detected: bool

    # ── Raw measurements ──────────────────────────────────────────────────────
    # Centering ratios: 0.5 = perfect, 1.0 = fully off-centre
    centering_h: float = 0.5
    centering_v: float = 0.5

    # Per-corner sharpness [TL, TR, BL, BR]: 0.0 = worn/rounded, 1.0 = sharp
    corner_scores: list[float] = field(default_factory=lambda: [0.0, 0.0, 0.0, 0.0])

    # Per-edge cleanliness [top, right, bottom, left]: 0.0 = worn, 1.0 = clean
    edge_scores: list[float] = field(default_factory=lambda: [0.0, 0.0, 0.0, 0.0])

    # ── Derived sub-scores (1–10 PSA scale) ───────────────────────────────────
    centering_score: float = 0.0
    corner_score: float = 0.0
    edge_score: float = 0.0
    surface_score: float = 0.0

    # ── Final estimate ────────────────────────────────────────────────────────
    # Weighted: centering 20 %, corners 45 %, edges 20 %, surface 15 %
    overall_cv_score: float = 0.0
