"""Validated data for one investor's onboarding answers.

Rules applied everywhere:
- "unknown" is an explicit answer, never replaced by 0 or a default.
- Lists (withdrawals, other investments, liabilities) have no default:
  "none" must be given explicitly as an empty list.
- Unexpected fields are rejected. This matters later, when a language model
  fills this model: it cannot slip in fields we did not define.
"""
import re
from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.enums import (
    Currency,
    FallReaction,
    LiabilityPurpose,
    Payout,
    RecoveryTime,
    UncertaintyComfort,
)

UNKNOWN = "unknown"
Unknown = Literal["unknown"]

# Generous cap so JPY amounts fit; it only catches absurd values such as typos
# with several extra zeros.
MAX_AMOUNT = 100_000_000_000

# Weights are in percent. 33.33 + 33.33 + 33.33 = 99.99 must pass.
WEIGHT_TOLERANCE = 0.05

Amount = Annotated[float, Field(ge=0, le=MAX_AMOUNT)]
PositiveAmount = Annotated[float, Field(gt=0, le=MAX_AMOUNT)]
Percent = Annotated[float, Field(ge=0, le=100)]

TICKER_PATTERN = re.compile(r"[A-Z]{1,5}(-[A-Z])?")


class StrictModel(BaseModel):
    """Base for every model: no unknown fields, no changes after creation."""
    model_config = ConfigDict(extra="forbid", frozen=True)


class Withdrawal(StrictModel):
    """Q8: one planned withdrawal before the goal."""
    amount: PositiveAmount
    when: date


class OtherInvestment(StrictModel):
    """Q9: one other saving or investment."""
    label: str = Field(min_length=1, max_length=100)
    value: Amount | Unknown


class Liability(StrictModel):
    """Q10: one loan or mortgage."""
    amount_owed: PositiveAmount
    interest_rate_pct: Percent | Unknown
    purpose: LiabilityPurpose


class Fees(StrictModel):
    """Q16: investing costs. Each one must be given, possibly as unknown."""
    per_trade: Amount | Unknown
    yearly_account_pct: Percent | Unknown
    conversion_pct: Percent | Unknown


class PortfolioLine(StrictModel):
    """Q17: one stock and its weight in percent."""
    ticker: str
    weight_pct: Annotated[float, Field(gt=0, le=100)]

    @field_validator("ticker")
    @classmethod
    def normalise_ticker(cls, value: str) -> str:
        # "brk.b" and "BRK-B" become the same ticker.
        ticker = value.strip().upper().replace(".", "-")
        if not TICKER_PATTERN.fullmatch(ticker):
            raise ValueError(f"'{value}' does not look like a US stock ticker")
        return ticker


class Profile(StrictModel):
    """All 18 onboarding answers, in questionnaire order."""
    age: int = Field(ge=18, le=100)                                       # Q1
    currency: Currency                                                    # Q2
    goal: str = Field(min_length=3, max_length=2000)                      # Q3
    horizon_years: int = Field(ge=1, le=60)                               # Q4
    portfolio_value: Amount                                               # Q5
    monthly_contribution: Amount                                          # Q6
    contribution_growth_pct: (
        Annotated[float, Field(ge=-100, le=100)] | Unknown                # Q7
    )
    withdrawals: list[Withdrawal]                                         # Q8
    other_investments: list[OtherInvestment]                              # Q9
    liabilities: list[Liability]                                          # Q10
    max_drawdown_pct: Percent                                             # Q11
    fall_reaction: FallReaction                                           # Q12
    recovery_time: RecoveryTime                                           # Q13
    uncertainty_comfort: UncertaintyComfort                               # Q14
    payout: Payout                                                        # Q15
    fees: Fees                                                            # Q16
    portfolio: list[PortfolioLine] = Field(min_length=1, max_length=10)   # Q17
    other_info: str = Field(default="", max_length=2000)                  # Q18

    @model_validator(mode="after")
    def check_portfolio(self) -> "Profile":
        tickers = [line.ticker for line in self.portfolio]
        duplicates = sorted({t for t in tickers if tickers.count(t) > 1})
        if duplicates:
            raise ValueError(f"Duplicate tickers: {', '.join(duplicates)}")

        total = sum(line.weight_pct for line in self.portfolio)
        if abs(total - 100) > WEIGHT_TOLERANCE:
            raise ValueError(f"Weights total {total:.2f}%, expected 100%")
        return self