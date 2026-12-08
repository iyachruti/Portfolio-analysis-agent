"""Tests for the onboarding data models. Run with: python -m pytest"""
import copy

import pytest
from pydantic import ValidationError

from app.models import UNKNOWN, Fees, PortfolioLine, Profile

# Investor A, the consistent baseline profile.
INVESTOR_A = {
    "age": 18,
    "currency": "USD",
    "goal": "I want $1M in today's dollars by my 50th birthday.",
    "horizon_years": 32,
    "portfolio_value": 2000,
    "monthly_contribution": 300,
    "contribution_growth_pct": 3,
    "withdrawals": [],
    "other_investments": [],
    "liabilities": [],
    "max_drawdown_pct": 40,
    "fall_reaction": "buy_more",
    "recovery_time": "over_3_years",
    "uncertainty_comfort": "agree",
    "payout": "capitalization",
    "fees": {"per_trade": 0, "yearly_account_pct": 0, "conversion_pct": 0},
    "portfolio": [
        {"ticker": "AMZN", "weight_pct": 40},
        {"ticker": "BRK-B", "weight_pct": 35},
        {"ticker": "TSLA", "weight_pct": 25},
    ],
    "other_info": "I started because a friend told me about Tesla.",
}


def make(**changes):
    """A copy of investor A with some answers changed."""
    data = copy.deepcopy(INVESTOR_A)
    data.update(changes)
    return data


def test_valid_profile_loads():
    profile = Profile(**INVESTOR_A)
    assert profile.age == 18
    assert len(profile.portfolio) == 3


def test_unknown_is_not_zero():
    fees = Fees(per_trade=UNKNOWN, yearly_account_pct=0, conversion_pct=0)
    assert fees.per_trade == UNKNOWN
    assert fees.per_trade != 0


def test_fees_cannot_be_left_out():
    with pytest.raises(ValidationError):
        Fees(per_trade=0, yearly_account_pct=0)  # type: ignore  # missing on purpose


def test_invalid_choice_rejected():
    with pytest.raises(ValidationError):
        Profile(**make(payout="monthly"))


def test_under_18_rejected():
    with pytest.raises(ValidationError):
        Profile(**make(age=15))


def test_weights_must_total_100():
    lines = [{"ticker": "AMZN", "weight_pct": 50}, {"ticker": "TSLA", "weight_pct": 40}]
    with pytest.raises(ValidationError, match="Weights total 90.00%"):
        Profile(**make(portfolio=lines))


def test_rounded_thirds_accepted():
    lines = [{"ticker": t, "weight_pct": 33.33} for t in ("AMZN", "TSLA", "AAPL")]
    Profile(**make(portfolio=lines))


def test_ticker_spellings_normalised():
    assert PortfolioLine(ticker=" brk.b ", weight_pct=10).ticker == "BRK-B"


def test_same_ticker_two_spellings_is_duplicate():
    lines = [{"ticker": "BRK.B", "weight_pct": 50}, {"ticker": "BRK-B", "weight_pct": 50}]
    with pytest.raises(ValidationError, match="Duplicate tickers: BRK-B"):
        Profile(**make(portfolio=lines))


def test_unexpected_field_rejected():
    with pytest.raises(ValidationError):
        Profile(**make(salary=50000))


def test_missing_list_rejected():
    data = make()
    del data["withdrawals"]
    with pytest.raises(ValidationError):
        Profile(**data)


def test_withdrawal_needs_a_date():
    with pytest.raises(ValidationError):
        Profile(**make(withdrawals=[{"amount": 30000}]))


def test_negative_contribution_growth_accepted():
    assert Profile(**make(contribution_growth_pct=-3)).contribution_growth_pct == -3


def test_liability_rate_can_be_unknown():
    debt = [{"amount_owed": 12000, "interest_rate_pct": UNKNOWN, "purpose": "consumption"}]
    profile = Profile(**make(liabilities=debt))
    assert profile.liabilities[0].interest_rate_pct == UNKNOWN