"""Fixed answer sets for the onboarding questionnaire.

Each enum lists the only values a question accepts, so a typo is rejected
instead of being stored. Points for the risk score are NOT stored here: they
live in app/scoring.py, so the scoring rules can change without touching the
questionnaire data.
"""
from enum import Enum


class Currency(str, Enum):
    """Q2: the currency the investor pays in. All amounts use it."""
    USD = "USD"
    EUR = "EUR"
    JPY = "JPY"


class Payout(str, Enum):
    """Q15: what the investor wants done with profits."""
    DIVIDENDS = "dividends"
    CAPITALIZATION = "capitalization"
    BOTH = "both"


class FallReaction(str, Enum):
    """Q12: reaction to a 24% fall over three months."""
    SELL_ALL = "sell_all"
    SELL_SOME = "sell_some"
    HOLD = "hold"
    BUY_MORE = "buy_more"


class RecoveryTime(str, Enum):
    """Q13: how long the investor could wait for money to recover."""
    UNDER_6_MONTHS = "under_6_months"
    SIX_TO_12_MONTHS = "6_to_12_months"
    ONE_TO_3_YEARS = "1_to_3_years"
    OVER_3_YEARS = "over_3_years"


class UncertaintyComfort(str, Enum):
    """Q14: agreement with "I am comfortable investing when the future is uncertain"."""
    STRONGLY_DISAGREE = "strongly_disagree"
    DISAGREE = "disagree"
    AGREE = "agree"
    STRONGLY_AGREE = "strongly_agree"


class LiabilityPurpose(str, Enum):
    """Q10: what a loan paid for."""
    CONSUMPTION = "consumption"
    INVESTMENT = "investment"
    MAIN_HOME = "main_home"