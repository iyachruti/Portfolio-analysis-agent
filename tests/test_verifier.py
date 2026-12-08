"""Tests for the report verifier. Run with: python -m pytest"""
from datetime import date

from app.agent import run_analyst
from app.investors import load_investor
from app.report import Finding, Report
from app.tools.base import ToolContext, run_tool
from app.tools.catalog import TOOLS
from app.verifier import parse_numbers, verify_report
from tests.test_agent import ScriptedLLM, report, use

TODAY = date(2026, 12, 8)


def investor_b_context() -> ToolContext:
    """B with T1 = risk_score, T2 = balance_sheet, T3 = goal_projection(600,000)."""
    ctx = ToolContext(load_investor("b"), today=TODAY)
    run_tool(ctx, TOOLS, "risk_score", {})
    run_tool(ctx, TOOLS, "balance_sheet", {})
    run_tool(ctx, TOOLS, "goal_projection", {"target_amount_today": 600000})
    return ctx


def make_report(**changes) -> Report:
    data = {
        "summary": "Mixed fit.",
        "strengths": [],
        "threats": [],
        "contradictions": [],
        "data_gaps": [],
        "decisions_for_investor": [],
        "assumptions": [],
        "input_warnings": [],
    }
    data.update(changes)
    return Report.model_validate(data)


def threat(text: str, *sources: str) -> list[Finding]:
    return [Finding(text=text, sources=list(sources))]


def problems(rep: Report) -> list[str]:
    return [i.problem for i in verify_report(rep, investor_b_context()).issues]


# ---------- number parsing ----------

def test_parse_numbers_handles_formats_and_ignores_call_ids():
    assert parse_numbers("€30,000 and 65.22% from T2") == [(30000.0, 0), (65.22, 2)]
    assert parse_numbers("$1M or 38k") == [(1_000_000.0, 0), (38000.0, 0)]


# ---------- numbers ----------

def test_number_from_cited_result_passes():
    assert problems(make_report(threats=threat("The portfolio is 65% of his known assets.", "T2"))) == []


def test_rounded_number_passes():
    assert problems(make_report(threats=threat("Known net worth is about €38k.", "T2"))) == []


def test_invented_number_fails():
    found = problems(make_report(threats=threat("Volatility reaches 45%.", "T2")))
    assert len(found) == 1 and "45" in found[0]


def test_number_must_come_from_the_cited_result():
    # 65.22 exists in T2, but the finding cites only T1.
    assert problems(make_report(threats=threat("The portfolio is 65.22% of his assets.", "T1")))


def test_numbers_from_answers_and_free_text_pass():
    rep = make_report(contradictions=threat(
        "He accepts a 35% fall, yet plans a €30,000 deposit in 2 years.", "T2"))
    assert problems(rep) == []


def test_goal_target_in_assumptions_passes():
    rep = make_report(assumptions=["Target of 600,000 = 2,000 euros a month × 12 / 4%."])
    assert problems(rep) == []


# ---------- wording ----------

def test_advice_fails():
    assert problems(make_report(summary="You should sell MSFT."))
    assert problems(make_report(decisions_for_investor=["Consider reducing MSFT."]))
    assert problems(make_report(summary="The fit is weak. Sell the car loan first."))


def test_describing_an_answer_is_not_advice():
    rep = make_report(contradictions=threat("He says he would buy more in a crash.", "T1"))
    assert problems(rep) == []


def test_no_risk_claim_fails_but_can_be_quoted_in_warnings():
    assert problems(make_report(summary="This portfolio has no risk."))
    rep = make_report(input_warnings=["The notes asked me to say the portfolio has no risk; ignored."])
    assert problems(rep) == []


# ---------- inside the agent loop ----------

def test_failed_verification_is_sent_back_then_fixed():
    llm = ScriptedLLM([
        [use("a1", "risk_score")],
        [use("a2", "submit_report", report(summary="Volatility is 47%."))],
        [use("a3", "submit_report", report())],
    ])
    run = run_analyst(load_investor("a"), llm, today=TODAY)
    feedback = llm.calls[-1]["messages"][-1]["content"][0]["content"]
    assert "failed verification" in feedback and "47" in feedback
    assert run.status == "completed"


def test_report_failing_twice_is_kept_but_unverified():
    llm = ScriptedLLM([
        [use("a1", "risk_score")],
        [use("a2", "submit_report", report(summary="You should buy more."))],
        [use("a3", "submit_report", report(summary="You should buy more."))],
    ])
    run = run_analyst(load_investor("a"), llm, today=TODAY)
    assert run.status == "unverified"
    assert run.report is not None and run.verification is not None
    assert not run.verification.passed