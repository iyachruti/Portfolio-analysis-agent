"""Risk tolerance score from questions 11 to 14.

Four questions, 10 points at most each, so the raw maximum is 40.
Score = raw * 2.5 (0 to 100). Categories are defined on RAW points, never on
the score, to avoid rounding problems at the boundaries.

The score measures risk TOLERANCE only. Risk capacity (what the investor can
afford to lose) is estimated separately by the agent.
"""
from dataclasses import dataclass

from app.enums import FallReaction, RecoveryTime, UncertaintyComfort
from app.models import Profile

SCORE_FACTOR = 2.5

# Q11: (upper limit in %, points). The first band whose limit is >= the answer applies.
DRAWDOWN_BANDS = [(5, 0), (10, 3), (15, 5), (25, 8)]
DRAWDOWN_ABOVE_LAST_BAND = 10

FALL_REACTION_POINTS = {
    FallReaction.SELL_ALL: 0,
    FallReaction.SELL_SOME: 3,
    FallReaction.HOLD: 7,
    FallReaction.BUY_MORE: 10,
}

RECOVERY_TIME_POINTS = {
    RecoveryTime.UNDER_6_MONTHS: 0,
    RecoveryTime.SIX_TO_12_MONTHS: 3,
    RecoveryTime.ONE_TO_3_YEARS: 7,
    RecoveryTime.OVER_3_YEARS: 10,
}

UNCERTAINTY_POINTS = {
    UncertaintyComfort.STRONGLY_DISAGREE: 0,
    UncertaintyComfort.DISAGREE: 3,
    UncertaintyComfort.AGREE: 7,
    UncertaintyComfort.STRONGLY_AGREE: 10,
}

# (highest raw points in the category, name). Checked from the lowest up.
CATEGORIES = [
    (8, "Conservative"),
    (16, "Moderately conservative"),
    (24, "Moderate"),
    (32, "Moderately aggressive"),
    (40, "Aggressive"),
]


@dataclass(frozen=True)
class RiskScore:
    """Result of the risk questionnaire, with the points of each answer."""
    drawdown_points: int
    fall_reaction_points: int
    recovery_time_points: int
    uncertainty_points: int
    raw: int
    score: float
    category: str


def drawdown_points(max_drawdown_pct: float) -> int:
    for limit, points in DRAWDOWN_BANDS:
        if max_drawdown_pct <= limit:
            return points
    return DRAWDOWN_ABOVE_LAST_BAND


def category_for(raw: int) -> str:
    for highest_raw, name in CATEGORIES:
        if raw <= highest_raw:
            return name
    raise ValueError(f"Raw points out of range: {raw}")


def compute_risk_score(
    max_drawdown_pct: float,
    fall_reaction: FallReaction,
    recovery_time: RecoveryTime,
    uncertainty_comfort: UncertaintyComfort,
) -> RiskScore:
    dd = drawdown_points(max_drawdown_pct)
    fr = FALL_REACTION_POINTS[fall_reaction]
    rt = RECOVERY_TIME_POINTS[recovery_time]
    uc = UNCERTAINTY_POINTS[uncertainty_comfort]
    raw = dd + fr + rt + uc
    return RiskScore(
        drawdown_points=dd,
        fall_reaction_points=fr,
        recovery_time_points=rt,
        uncertainty_points=uc,
        raw=raw,
        score=raw * SCORE_FACTOR,
        category=category_for(raw),
    )


def score_profile(profile: Profile) -> RiskScore:
    """Convenience wrapper: score a validated Profile."""
    return compute_risk_score(
        profile.max_drawdown_pct,
        profile.fall_reaction,
        profile.recovery_time,
        profile.uncertainty_comfort,
    )