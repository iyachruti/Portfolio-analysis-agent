"""Tests for the risk score. Run with: python -m pytest"""
import pytest

from app.enums import FallReaction, RecoveryTime, UncertaintyComfort
from app.models import Profile
from app.scoring import category_for, compute_risk_score, drawdown_points, score_profile
from tests.test_models import INVESTOR_A, make


@pytest.mark.parametrize(
    "lower_raw, upper_raw, lower_name, upper_name",
    [
        (8, 9, "Conservative", "Moderately conservative"),
        (16, 17, "Moderately conservative", "Moderate"),
        (24, 25, "Moderate", "Moderately aggressive"),
        (32, 33, "Moderately aggressive", "Aggressive"),
    ],
)
def test_category_boundaries(lower_raw, upper_raw, lower_name, upper_name):
    assert category_for(lower_raw) == lower_name
    assert category_for(upper_raw) == upper_name


def test_category_extremes():
    assert category_for(0) == "Conservative"
    assert category_for(40) == "Aggressive"


def test_category_out_of_range_rejected():
    with pytest.raises(ValueError):
        category_for(41)


@pytest.mark.parametrize(
    "drawdown, expected",
    [(0, 0), (5, 0), (5.01, 3), (10, 3), (10.01, 5), (15, 5), (15.01, 8), (25, 8), (25.01, 10), (100, 10)],
)
def test_drawdown_bands(drawdown, expected):
    assert drawdown_points(drawdown) == expected


def test_minimum_and_maximum_scores():
    low = compute_risk_score(0, FallReaction.SELL_ALL, RecoveryTime.UNDER_6_MONTHS, UncertaintyComfort.STRONGLY_DISAGREE)
    high = compute_risk_score(100, FallReaction.BUY_MORE, RecoveryTime.OVER_3_YEARS, UncertaintyComfort.STRONGLY_AGREE)
    assert (low.raw, low.score, low.category) == (0, 0, "Conservative")
    assert (high.raw, high.score, high.category) == (40, 100, "Aggressive")


def test_score_is_raw_times_two_and_a_half():
    result = compute_risk_score(15, FallReaction.HOLD, RecoveryTime.SIX_TO_12_MONTHS, UncertaintyComfort.AGREE)
    assert result.raw == 5 + 7 + 3 + 7
    assert result.score == 55.0


def test_investor_a_is_aggressive():
    result = score_profile(Profile(**INVESTOR_A))
    assert result.raw == 10 + 10 + 10 + 7
    assert result.score == 92.5
    assert result.category == "Aggressive"


def test_investor_b_hides_a_contradiction_behind_a_moderate_label():
    # Buys more in a crash, but needs a fast recovery and dislikes uncertainty.
    b = make(
        max_drawdown_pct=35,
        fall_reaction="buy_more",
        recovery_time="under_6_months",
        uncertainty_comfort="disagree",
    )
    result = score_profile(Profile(**b))
    assert (result.raw, result.score, result.category) == (23, 57.5, "Moderate")
    assert result.fall_reaction_points == 10 and result.recovery_time_points == 0


def test_investor_c_is_moderately_conservative():
    c = make(
        max_drawdown_pct=10,
        fall_reaction="sell_some",
        recovery_time="6_to_12_months",
        uncertainty_comfort="disagree",
    )
    result = score_profile(Profile(**c))
    assert (result.raw, result.score, result.category) == (12, 30.0, "Moderately conservative")