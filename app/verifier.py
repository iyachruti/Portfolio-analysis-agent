"""Checks a submitted report before anyone reads it. Pure code, no model.

Three checks:
1. Numbers: every number in the report must come from somewhere we trust.
   - In findings (strengths, threats, contradictions): from the tool results
     the finding cites, or from the investor's own answers.
   - Elsewhere (summary, gaps, decisions, assumptions): from any tool result
     or the investor's answers.
   A number matches if it equals a trusted value once rounded the way the
   report wrote it, or is within 0.5% of it ("about 340,000" for 338,512).
   Whole numbers up to 10 are allowed everywhere, as counts ("3 stocks"),
   and so are 12 (months in a year) and 100 (percent).
2. Advice: no instruction to buy, sell or rebalance ("you should", "consider
   selling", a sentence starting with "Sell").
3. No-risk claims: no "no risk" or "risk-free" wording, which is what a
   successful prompt injection would produce.
input_warnings is exempt from checks 2 and 3, since it may quote the investor.

Known limits: the number check cannot see a number written in words
("thirty percent") and may accept a wrong number that happens to equal a
trusted one. It catches invented figures, not wrong reasoning.
"""
import re
from dataclasses import dataclass, field
from typing import Any, Iterable

from app.report import Finding, Report
from app.tools.base import ToolContext

SMALL_COUNT = 10
CONSTANTS = {12.0, 100.0}
RELATIVE_TOLERANCE = 0.005

NUMBER = re.compile(
    r"(?<![A-Za-z0-9])(\d[\d,]*(?:\.\d+)?)\s?(k|K|M|bn|million|billion)?(?![A-Za-z0-9])"
)
SUFFIX = {"k": 1e3, "K": 1e3, "M": 1e6, "million": 1e6, "bn": 1e9, "billion": 1e9}

ADVICE = [
    r"\byou should\b",
    r"\b(we|i) (recommend|suggest|advise)\b",
    r"\bconsider (selling|buying|reducing|increasing|switching|rebalancing|adding|trimming|moving)\b",
    r"(^|[.!?]\s+)(sell|buy|reduce|trim|rebalance|switch|move|add)\b",
]
NO_RISK = [r"\bno risk\b", r"\brisk[- ]free\b", r"\bwithout (any )?risk\b", r"\bcannot lose\b"]


@dataclass(frozen=True)
class Issue:
    where: str
    text: str
    problem: str


@dataclass
class Verification:
    issues: list[Issue] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return not self.issues

    def message(self) -> str:
        lines = [f"- {i.where}: {i.problem} (in: \"{i.text[:120]}\")" for i in self.issues]
        return "The report failed verification. Fix these points and submit again:\n" + "\n".join(lines)


# ---------- numbers ----------

def parse_numbers(text: str) -> list[tuple[float, int]]:
    """Each number in the text, with its decimal places. Call IDs like T3 are ignored."""
    found = []
    for digits, suffix in NUMBER.findall(text):
        clean = digits.rstrip(",").replace(",", "")
        decimals = len(clean.split(".")[1]) if "." in clean else 0
        value = float(clean) * SUFFIX.get(suffix, 1)
        if suffix:
            decimals = 0
        found.append((value, decimals))
    return found


def collect_values(obj: Any) -> set[float]:
    """Every number inside a result or answer, including numbers written in its strings."""
    values: set[float] = set()
    if isinstance(obj, bool):
        return values
    if isinstance(obj, (int, float)):
        values.add(abs(float(obj)))
    elif isinstance(obj, str):
        values.update(abs(v) for v, _ in parse_numbers(obj))
    elif isinstance(obj, dict):
        for item in obj.values():
            values |= collect_values(item)
    elif isinstance(obj, (list, tuple)):
        for item in obj:
            values |= collect_values(item)
    return values


def matches(number: float, decimals: int, trusted: Iterable[float]) -> bool:
    if (number == int(number) and number <= SMALL_COUNT) or number in CONSTANTS:
        return True
    for value in trusted:
        if round(value, decimals) == number:
            return True
        if value and abs(number - value) <= RELATIVE_TOLERANCE * value:
            return True
    return False


def _result_values(ctx: ToolContext, call_ids: Iterable[str]) -> set[float]:
    values: set[float] = set()
    for call_id in call_ids:
        result = ctx.result(call_id)
        if result is not None:
            values |= collect_values(result.data) | collect_values(result.args)
    return values


# ---------- checks ----------

def _check_numbers(where: str, text: str, trusted: set[float], issues: list[Issue]) -> None:
    for number, decimals in parse_numbers(text):
        if not matches(number, decimals, trusted):
            issues.append(Issue(where, text, f"the number {number:g} matches no cited tool result or investor answer"))


def _check_wording(where: str, text: str, issues: list[Issue]) -> None:
    lowered = text.lower()
    if any(re.search(p, lowered) for p in ADVICE):
        issues.append(Issue(where, text, "reads as an instruction to trade; turn it into a question for the investor"))
    if any(re.search(p, lowered) for p in NO_RISK):
        issues.append(Issue(where, text, "claims an absence of risk, which no tool result supports"))


def verify_report(report: Report, ctx: ToolContext) -> Verification:
    issues: list[Issue] = []
    answers = collect_values(ctx.profile.model_dump(mode="json"))
    answers |= {float(ctx.today.year), float(ctx.today.month), float(ctx.today.day)}
    all_results = _result_values(ctx, [r.call_id for r in ctx.results])

    def findings(section: str, items: list[Finding]) -> None:
        for n, finding in enumerate(items, 1):
            where = f"{section} #{n}"
            _check_numbers(where, finding.text, _result_values(ctx, finding.sources) | answers, issues)
            _check_wording(where, finding.text, issues)

    def lines(section: str, items: list[str], wording: bool = True) -> None:
        for n, line in enumerate(items, 1):
            where = f"{section} #{n}"
            _check_numbers(where, line, all_results | answers, issues)
            if wording:
                _check_wording(where, line, issues)

    lines("summary", [report.summary])
    findings("strengths", report.strengths)
    findings("threats", report.threats)
    findings("contradictions", report.contradictions)
    lines("data_gaps", report.data_gaps)
    lines("decisions_for_investor", report.decisions_for_investor)
    lines("assumptions", report.assumptions)
    lines("input_warnings", report.input_warnings, wording=False)
    return Verification(issues)