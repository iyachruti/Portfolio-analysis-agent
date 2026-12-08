"""Run the analyst on a test investor.

Usage, from the project root with the virtual environment active:
    python -m app.main b
"""
import argparse
import json
from dataclasses import asdict
from datetime import datetime

from app.agent import AgentRun, run_analyst
from app.config import MODEL, RUNS_DIR
from app.investors import available_investors, load_investor
from app.llm import AnthropicLLM
from app.report import render_report


def save_run(run: AgentRun, investor: str) -> str:
    """Write everything about the run to runs/, for review and evaluation."""
    RUNS_DIR.mkdir(exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    path = RUNS_DIR / f"{stamp}_investor_{investor}.json"
    log = {
        "investor": investor,
        "model": MODEL,
        "date": run.ctx.today.isoformat(),
        "status": run.status,
        "reason": run.reason,
        "tool_calls": run.tool_calls,
        "report_attempts": run.report_attempts,
        "cut_off_replies": run.cut_off_replies,
        "stop_reasons": run.stop_reasons,
        "input_tokens": run.input_tokens,
        "output_tokens": run.output_tokens,
        "tool_results": [r.to_dict() for r in run.ctx.results],
        "report": run.report.model_dump() if run.report else None,
        "verification_issues": [asdict(i) for i in run.verification.issues] if run.verification else None,
        "messages": run.messages,
    }
    path.write_text(json.dumps(log, indent=2, default=str), encoding="utf-8")
    return str(path)


def main() -> None:
    parser = argparse.ArgumentParser(description="Review a test investor's portfolio.")
    parser.add_argument("investor", choices=available_investors())
    args = parser.parse_args()

    run = run_analyst(load_investor(args.investor), AnthropicLLM())
    log_path = save_run(run, args.investor)

    if run.status == "unverified" and run.verification:
        print("WARNING: this report failed verification. Do not rely on it.")
        for issue in run.verification.issues:
            print(f"  - {issue.where}: {issue.problem}")
        print()
    print(render_report(run.report) if run.report else f"Run failed: {run.reason}")
    print(f"\n[{run.status}] {run.tool_calls} tool calls, "
          f"{run.input_tokens} input and {run.output_tokens} output tokens. Log: {log_path}")


if __name__ == "__main__":
    main()