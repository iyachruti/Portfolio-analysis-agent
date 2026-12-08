"""The only file that talks to a model provider.

The agent depends on the LLM protocol below, not on Anthropic directly. Tests
use a scripted fake that follows the same protocol, so they cost nothing.
Messages and content blocks use the Anthropic format.
"""
from dataclasses import dataclass
from typing import Any, Protocol, cast

from app.config import MAX_TOKENS, MODEL


@dataclass
class LLMResponse:
    content: list[dict[str, Any]]   # text and tool_use blocks, as plain dicts
    stop_reason: str
    input_tokens: int = 0
    output_tokens: int = 0


class LLM(Protocol):
    def create(self, system: str, messages: list[dict], tools: list[dict]) -> LLMResponse: ...


class AnthropicLLM:
    """Calls Claude through the official SDK. Reads ANTHROPIC_API_KEY from .env."""

    def __init__(self, model: str = MODEL, max_tokens: int = MAX_TOKENS):
        # Imported here so tests run without the SDK or an API key.
        from anthropic import Anthropic
        from dotenv import load_dotenv

        load_dotenv()
        self.client = Anthropic()
        self.model = model
        self.max_tokens = max_tokens

    def create(self, system: str, messages: list[dict], tools: list[dict]) -> LLMResponse:
        from anthropic.types import MessageParam, ToolParam

        response = self.client.messages.create(
            model=self.model,
            max_tokens=self.max_tokens,
            system=system,
            # Our plain dicts already follow the API format; cast tells the type
            # checker so. It changes nothing when the code runs.
            messages=cast(list[MessageParam], messages),
            tools=cast(list[ToolParam], tools),
        )
        content = []
        for block in response.content:
            if block.type == "text":
                content.append({"type": "text", "text": block.text})
            elif block.type == "tool_use":
                content.append({"type": "tool_use", "id": block.id, "name": block.name, "input": block.input})
        return LLMResponse(
            content=content,
            stop_reason=response.stop_reason or "",
            input_tokens=response.usage.input_tokens,
            output_tokens=response.usage.output_tokens,
        )