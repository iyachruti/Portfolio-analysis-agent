"""The framework every agent tool uses.

How a tool call works:
1. The model asks for a tool by name, with arguments (JSON).
2. run_tool() checks the name, runs the function and catches every error.
3. The result gets an ID (T1, T2, ...) that the report must cite for each figure.
   The verifier later checks every figure against these stored results.

Design choices:
- Tools read the investor's validated Profile from the ToolContext. The model
  never passes the portfolio itself, so it cannot alter it.
- A tool never crashes the agent: bad arguments and failures come back as a
  result with status "error", which the model can read and react to.
- Every result says how complete its data is, and lists what is missing.
"""
from dataclasses import asdict, dataclass, field
from datetime import date
from typing import Any, Callable, Literal

from app.models import Profile

Status = Literal["complete", "partial", "missing", "error"]


class ToolError(Exception):
    """Raised by a tool for a problem the model should read (e.g. bad argument)."""


@dataclass
class ToolOutput:
    """What a tool function returns."""
    data: dict[str, Any]
    status: Status = "complete"
    missing: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class ToolResult:
    """A ToolOutput plus its ID, the tool name and the arguments used."""
    call_id: str
    tool: str
    args: dict[str, Any]
    status: Status
    data: dict[str, Any]
    missing: list[str]
    notes: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class Tool:
    name: str
    description: str          # read by the model: this is a prompt, write it carefully
    input_schema: dict[str, Any]
    function: Callable[..., ToolOutput]


class ToolContext:
    """Everything one agent run shares: the investor and the results so far."""

    def __init__(self, profile: Profile, today: date | None = None):
        self.profile = profile
        # Fixed for the whole run; tests pass a date so results never depend on the clock.
        self.today = today or date.today()
        self.results: list[ToolResult] = []

    def next_call_id(self) -> str:
        return f"T{len(self.results) + 1}"

    def result(self, call_id: str) -> ToolResult | None:
        return next((r for r in self.results if r.call_id == call_id), None)


def run_tool(ctx: ToolContext, tools: list[Tool], name: str, args: dict[str, Any]) -> ToolResult:
    call_id = ctx.next_call_id()
    tool = next((t for t in tools if t.name == name), None)

    if tool is None:
        output = ToolOutput(data={}, status="error", notes=[f"Unknown tool '{name}'."])
    else:
        try:
            output = tool.function(ctx, **args)
        except ToolError as exc:
            output = ToolOutput(data={}, status="error", notes=[str(exc)])
        except TypeError:
            output = ToolOutput(data={}, status="error", notes=[f"Wrong arguments for '{name}': {sorted(args)}."])
        except Exception:  # never let a tool crash the run, never leak internals
            output = ToolOutput(data={}, status="error", notes=[f"'{name}' failed internally."])

    result = ToolResult(
        call_id=call_id,
        tool=name,
        args=dict(args),
        status=output.status,
        data=output.data,
        missing=output.missing,
        notes=output.notes,
    )
    ctx.results.append(result)
    return result


def tool_definitions(tools: list[Tool]) -> list[dict[str, Any]]:
    """The tool list in the format the Anthropic API expects."""
    return [{"name": t.name, "description": t.description, "input_schema": t.input_schema} for t in tools]