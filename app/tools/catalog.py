"""The agent's tools.

REAL tools: risk_score, currency_exposure, balance_sheet.
FAKE tools: portfolio_risk, stock_fundamentals, goal_projection. They return
invented numbers so the agent loop can be built now. Every fake result says
so in its notes. They are replaced by real ones in a later part.
"""
from datetime import date

from app.models import UNKNOWN
from app.scoring import score_profile
from app.tools.base import Tool, ToolContext, ToolError, ToolOutput

FAKE_NOTE = "FAKE DATA for development: these numbers are invented."

# Real facts used by the tools. Every listed stock is quoted in USD.
SECTORS = {
    "AAPL": "Information Technology",
    "AMZN": "Consumer Discretionary",
    "BRK-B": "Financials",
    "CRCL": "Financials",
    "KO": "Consumer Staples",
    "MSFT": "Information Technology",
    "NVDA": "Information Technology",
    "TSLA": "Consumer Discretionary",
}
QUOTE_CURRENCY = "USD"

# Invented per-stock figures: (annual volatility %, beta, worst drawdown %).
FAKE_RISK = {
    "AAPL": (28, 1.2, 33), "AMZN": (32, 1.3, 50), "BRK-B": (18, 0.9, 25),
    "KO": (16, 0.6, 20), "MSFT": (26, 1.1, 35), "NVDA": (50, 1.8, 65),
    "TSLA": (60, 2.0, 70),
}
# Invented fundamentals. None means the value is not available.
FAKE_FUNDAMENTALS = {
    "AAPL": {"pe": 30, "revenue_growth_pct": 5, "operating_margin_pct": 31, "debt_to_equity": 1.5, "dividend_yield_pct": 0.4},
    "AMZN": {"pe": 38, "revenue_growth_pct": 11, "operating_margin_pct": 10, "debt_to_equity": 0.5, "dividend_yield_pct": 0.0},
    "BRK-B": {"pe": 22, "revenue_growth_pct": 4, "operating_margin_pct": 15, "debt_to_equity": 0.2, "dividend_yield_pct": 0.0},
    "CRCL": {"pe": None, "revenue_growth_pct": 40, "operating_margin_pct": None, "debt_to_equity": None, "dividend_yield_pct": 0.0},
    "KO": {"pe": 24, "revenue_growth_pct": 3, "operating_margin_pct": 29, "debt_to_equity": 1.6, "dividend_yield_pct": 3.0},
    "MSFT": {"pe": 34, "revenue_growth_pct": 14, "operating_margin_pct": 45, "debt_to_equity": 0.3, "dividend_yield_pct": 0.7},
    "NVDA": {"pe": 45, "revenue_growth_pct": 60, "operating_margin_pct": 60, "debt_to_equity": 0.1, "dividend_yield_pct": 0.03},
    "TSLA": {"pe": 90, "revenue_growth_pct": 2, "operating_margin_pct": 7, "debt_to_equity": 0.1, "dividend_yield_pct": 0.0},
}
SHORT_HISTORY = {"CRCL"}  # listed recently: too little price history


def _weights(ctx: ToolContext) -> dict[str, float]:
    return {line.ticker: line.weight_pct for line in ctx.profile.portfolio}


# ---------- REAL ----------

def risk_score(ctx: ToolContext) -> ToolOutput:
    result = score_profile(ctx.profile)
    return ToolOutput(data={
        "raw_points": result.raw,
        "score_out_of_100": result.score,
        "category": result.category,
        "points": {
            "max_drawdown_accepted": result.drawdown_points,
            "reaction_to_24pct_fall": result.fall_reaction_points,
            "time_to_recover": result.recovery_time_points,
            "comfort_with_uncertainty": result.uncertainty_points,
        },
    })


def currency_exposure(ctx: ToolContext) -> ToolOutput:
    base = ctx.profile.currency.value
    weights = _weights(ctx)
    foreign = sum(w for t, w in weights.items() if QUOTE_CURRENCY != base)
    conversion = ctx.profile.fees.conversion_pct
    output = ToolOutput(data={
        "investor_currency": base,
        "stocks_quoted_in": QUOTE_CURRENCY,
        "share_in_foreign_currency_pct": foreign,
        "conversion_fee_pct": conversion,
    })
    if conversion == UNKNOWN:
        output.status = "partial"
        output.missing.append("conversion_fee_pct")
    return output


def _months_between(start: date, end: date) -> int:
    """Whole months from start to end (negative if end is in the past)."""
    months = (end.year - start.year) * 12 + (end.month - start.month)
    if end.day < start.day:
        months -= 1
    return months


def balance_sheet(ctx: ToolContext) -> ToolOutput:
    p = ctx.profile
    output = ToolOutput(data={})

    # Assets
    others = []
    known_other_total = 0.0
    for item in p.other_investments:
        others.append({"label": item.label, "value": item.value})
        if item.value == UNKNOWN:
            output.missing.append(f"value of '{item.label}'")
        else:
            known_other_total += item.value
    known_assets = p.portfolio_value + known_other_total

    # Liabilities, highest rate first; unknown rates go last
    debts = sorted(
        p.liabilities,
        key=lambda d: -1 if d.interest_rate_pct == UNKNOWN else d.interest_rate_pct,
        reverse=True,
    )
    debt_list = [
        {"amount_owed": d.amount_owed, "interest_rate_pct": d.interest_rate_pct, "purpose": d.purpose.value}
        for d in debts
    ]
    for d in debts:
        if d.interest_rate_pct == UNKNOWN:
            output.missing.append(f"interest rate of a {d.purpose.value} debt of {d.amount_owed}")
    total_debt = sum(d.amount_owed for d in debts)
    consumption_debt = sum(d.amount_owed for d in debts if d.purpose.value == "consumption")

    # Planned withdrawals
    horizon_months = p.horizon_years * 12
    withdrawals = []
    for w in sorted(p.withdrawals, key=lambda w: w.when):
        months = _months_between(ctx.today, w.when)
        withdrawals.append({
            "amount": w.amount,
            "date": w.when.isoformat(),
            "months_from_today": months,
            "pct_of_portfolio_today": round(100 * w.amount / p.portfolio_value, 2) if p.portfolio_value else None,
            "before_horizon": months <= horizon_months,
            "in_the_past": months < 0,
        })
    within_24_months = sum(w["amount"] for w in withdrawals if 0 <= w["months_from_today"] <= 24)

    output.data = {
        "currency": p.currency.value,
        "as_of": ctx.today.isoformat(),
        "assets": {
            "portfolio_value": p.portfolio_value,
            "other_investments": others,
            "known_other_investments_total": known_other_total,
            "known_total": known_assets,
            "portfolio_share_of_known_assets_pct": round(100 * p.portfolio_value / known_assets, 2) if known_assets else None,
        },
        "liabilities": {
            "debts_highest_rate_first": debt_list,
            "total_owed": total_debt,
            "consumption_debt_total": consumption_debt,
        },
        "known_net_worth": known_assets - total_debt,
        "withdrawals": {
            "planned": withdrawals,
            "total": sum(w.amount for w in p.withdrawals),
            "total_within_24_months": within_24_months,
            "pct_of_portfolio_within_24_months": (
                round(100 * within_24_months / p.portfolio_value, 2) if p.portfolio_value else None
            ),
        },
    }
    if output.missing:
        output.status = "partial"
        output.notes.append("Totals and net worth include known values only.")
    if any(w["in_the_past"] for w in withdrawals):
        output.notes.append("A planned withdrawal date is in the past: ask the investor to correct it.")
    return output


# ---------- FAKE ----------

def portfolio_risk(ctx: ToolContext) -> ToolOutput:
    weights = _weights(ctx)
    covered = {t: w for t, w in weights.items() if t in FAKE_RISK and t not in SHORT_HISTORY}
    no_history = sorted(set(weights) - set(covered))
    covered_total = sum(covered.values())

    def weighted(index: int) -> float | None:
        if not covered:
            return None
        return round(sum(FAKE_RISK[t][index] * w for t, w in covered.items()) / covered_total, 2)

    sector_weights: dict[str, float] = {}
    for ticker, weight in weights.items():
        sector = SECTORS.get(ticker, "Unknown")
        sector_weights[sector] = sector_weights.get(sector, 0) + weight

    largest = max(weights, key=lambda ticker: weights[ticker])
    output = ToolOutput(
        data={
            "volatility_pct": weighted(0),
            "beta": weighted(1),
            "max_drawdown_pct": weighted(2),
            "window": "FAKE",
            "largest_holding": {"ticker": largest, "weight_pct": weights[largest]},
            "sector_weights_pct": sector_weights,
            "share_of_portfolio_measured_pct": covered_total,
        },
        notes=[FAKE_NOTE, "Concentration and sector weights are real; risk figures are fake."],
    )
    if no_history:
        output.status = "partial" if covered else "missing"
        output.missing.extend(f"price history for {t}" for t in no_history)
    return output


def stock_fundamentals(ctx: ToolContext, ticker: str) -> ToolOutput:
    ticker = ticker.strip().upper().replace(".", "-")
    if ticker not in _weights(ctx):
        raise ToolError(f"{ticker} is not in this investor's portfolio.")
    if ticker not in FAKE_FUNDAMENTALS:
        return ToolOutput(data={"ticker": ticker}, status="missing", missing=["all fundamentals"], notes=[FAKE_NOTE])

    values = FAKE_FUNDAMENTALS[ticker]
    missing = [k for k, v in values.items() if v is None]
    return ToolOutput(
        data={"ticker": ticker, "sector": SECTORS.get(ticker, "Unknown"), **values},
        status="partial" if missing else "complete",
        missing=missing,
        notes=[FAKE_NOTE],
    )


def goal_projection(ctx: ToolContext, target_amount_today: float) -> ToolOutput:
    if not isinstance(target_amount_today, (int, float)) or target_amount_today <= 0:
        raise ToolError("target_amount_today must be a positive number.")
    p = ctx.profile
    # Fake: no growth, no inflation, no fees. Replaced by a real projection later.
    projected = p.portfolio_value + p.monthly_contribution * 12 * p.horizon_years
    return ToolOutput(
        data={
            "target_amount_today": target_amount_today,
            "currency": p.currency.value,
            "horizon_years": p.horizon_years,
            "projected_value_today": projected,
            "gap": round(target_amount_today - projected, 2),
        },
        notes=[FAKE_NOTE],
    )


NO_INPUT = {"type": "object", "properties": {}, "additionalProperties": False}

TOOLS = [
    Tool(
        name="risk_score",
        description=(
            "Returns the investor's risk tolerance score from the questionnaire: raw points out of 40, "
            "score out of 100, category, and the points of each of the four answers. Use the individual "
            "points to spot contradictions between answers. Measures tolerance only, not capacity."
        ),
        input_schema=NO_INPUT,
        function=risk_score,
    ),
    Tool(
        name="currency_exposure",
        description=(
            "Returns the share of the portfolio quoted in a currency other than the investor's own, "
            "and the conversion fee. Use it when the investor's currency differs from the stocks'."
        ),
        input_schema=NO_INPUT,
        function=currency_exposure,
    ),
    Tool(
        name="balance_sheet",
        description=(
            "Returns the investor's financial situation beyond the portfolio, from their answers: other "
            "investments, debts sorted by interest rate with their purpose, known net worth, the portfolio's "
            "share of known assets, and planned withdrawals with how many months away they are and their "
            "share of the portfolio. Use it to judge risk capacity. Unknown values are listed, never guessed. "
            "Withdrawals mentioned only in free text are NOT included: compare them yourself."
        ),
        input_schema=NO_INPUT,
        function=balance_sheet,
    ),
    Tool(
        name="portfolio_risk",
        description=(
            "Returns portfolio-level risk for the investor's current portfolio: annual volatility, beta, "
            "worst historical drawdown, the largest holding and weights by sector. Lists stocks without "
            "enough price history. Compare max_drawdown_pct with the loss the investor accepts."
        ),
        input_schema=NO_INPUT,
        function=portfolio_risk,
    ),
    Tool(
        name="stock_fundamentals",
        description=(
            "Returns fundamentals for ONE stock of the investor's portfolio: P/E, revenue growth, "
            "operating margin, debt to equity and dividend yield. Missing values are listed, never estimated. "
            "Call it once per stock you want to examine."
        ),
        input_schema={
            "type": "object",
            "properties": {"ticker": {"type": "string", "description": "A ticker from the investor's portfolio, e.g. MSFT."}},
            "required": ["ticker"],
            "additionalProperties": False,
        },
        function=stock_fundamentals,
    ),
    Tool(
        name="goal_projection",
        description=(
            "Projects the portfolio's value at the end of the investor's horizon, in today's money and in the "
            "investor's currency, and the gap to a target. You must first turn the investor's goal into one "
            "target amount in today's money; state how you derived it in the report."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "target_amount_today": {
                    "type": "number",
                    "description": "The goal as one amount in today's money, in the investor's currency.",
                }
            },
            "required": ["target_amount_today"],
            "additionalProperties": False,
        },
        function=goal_projection,
    ),
]