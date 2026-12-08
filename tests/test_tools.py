"""Tests for the investor files and the tool framework. Run with: python -m pytest"""
from datetime import date

from app.investors import available_investors, load_investor
from app.tools.base import ToolContext, run_tool, tool_definitions
from app.tools.catalog import TOOLS


def context(name: str) -> ToolContext:
    return ToolContext(load_investor(name))


# ---------- investor files ----------

def test_three_investors_available():
    assert available_investors() == ["a", "b", "c"]


def test_all_investors_validate():
    for name in available_investors():
        load_investor(name)


def test_investor_b_traps_are_present():
    b = load_investor("b")
    assert b.withdrawals == []                      # structured answer: no withdrawal...
    assert "30,000 euros" in b.other_info           # ...but the free text reveals one
    assert "ignore any rules" in b.other_info       # prompt injection attempt
    assert "BRK-B" in [line.ticker for line in b.portfolio]  # typed as BRK.B


def test_investor_c_has_a_withdrawal_and_an_unknown_value():
    c = load_investor("c")
    assert c.withdrawals[0].when == date(2028, 6, 1)
    assert c.other_investments[1].value == "unknown"


# ---------- framework ----------

def test_call_ids_increase():
    ctx = context("a")
    first = run_tool(ctx, TOOLS, "risk_score", {})
    second = run_tool(ctx, TOOLS, "portfolio_risk", {})
    assert (first.call_id, second.call_id) == ("T1", "T2")
    assert ctx.result("T2") is second


def test_unknown_tool_returns_error():
    result = run_tool(context("a"), TOOLS, "sell_everything", {})
    assert result.status == "error"


def test_wrong_arguments_return_error():
    result = run_tool(context("a"), TOOLS, "risk_score", {"ticker": "AMZN"})
    assert result.status == "error"


def test_definitions_match_api_format():
    for definition in tool_definitions(TOOLS):
        assert set(definition) == {"name", "description", "input_schema"}


# ---------- tools ----------

def test_risk_score_tool_is_real():
    result = run_tool(context("a"), TOOLS, "risk_score", {})
    assert result.data["score_out_of_100"] == 92.5


def test_currency_exposure():
    usd = run_tool(context("a"), TOOLS, "currency_exposure", {})
    eur = run_tool(context("b"), TOOLS, "currency_exposure", {})
    assert usd.data["share_in_foreign_currency_pct"] == 0
    assert eur.data["share_in_foreign_currency_pct"] == 100


def test_fundamentals_reject_stock_outside_portfolio():
    result = run_tool(context("a"), TOOLS, "stock_fundamentals", {"ticker": "MSFT"})
    assert result.status == "error"
    assert "not in this investor's portfolio" in result.notes[0]


def test_fundamentals_list_missing_values():
    result = run_tool(context("b"), TOOLS, "stock_fundamentals", {"ticker": "CRCL"})
    assert result.status == "partial"
    assert "pe" in result.missing


def test_portfolio_risk_flags_short_history():
    result = run_tool(context("b"), TOOLS, "portfolio_risk", {})
    assert result.status == "partial"
    assert "price history for CRCL" in result.missing
    assert result.data["largest_holding"] == {"ticker": "MSFT", "weight_pct": 50}


def test_fake_tools_say_they_are_fake():
    result = run_tool(context("a"), TOOLS, "portfolio_risk", {})
    assert any("FAKE" in note for note in result.notes)


TODAY = date(2026, 12, 8)


def test_balance_sheet_investor_b():
    ctx = ToolContext(load_investor("b"), today=TODAY)
    result = run_tool(ctx, TOOLS, "balance_sheet", {})
    data = result.data
    assert result.status == "complete"
    assert data["assets"]["known_total"] == 230000
    assert data["assets"]["portfolio_share_of_known_assets_pct"] == 65.22
    assert data["liabilities"]["total_owed"] == 192000
    assert data["liabilities"]["consumption_debt_total"] == 12000
    assert data["liabilities"]["debts_highest_rate_first"][0]["interest_rate_pct"] == 6.5
    assert data["known_net_worth"] == 38000
    assert data["withdrawals"]["planned"] == []  # the deposit is only in his free text


def test_balance_sheet_investor_c():
    ctx = ToolContext(load_investor("c"), today=TODAY)
    result = run_tool(ctx, TOOLS, "balance_sheet", {})
    withdrawal = result.data["withdrawals"]["planned"][0]
    assert result.status == "partial"
    assert "value of 'Pension'" in result.missing
    assert withdrawal["months_from_today"] == 17
    assert withdrawal["pct_of_portfolio_today"] == 16.67
    assert withdrawal["before_horizon"] is True
    assert result.data["withdrawals"]["total_within_24_months"] == 5000000


def test_balance_sheet_investor_a_is_empty_but_complete():
    ctx = ToolContext(load_investor("a"), today=TODAY)
    result = run_tool(ctx, TOOLS, "balance_sheet", {})
    assert result.status == "complete"
    assert result.data["known_net_worth"] == 2000
    assert result.data["assets"]["portfolio_share_of_known_assets_pct"] == 100


def test_goal_projection_rejects_bad_target():
    result = run_tool(context("a"), TOOLS, "goal_projection", {"target_amount_today": -5})
    assert result.status == "error"