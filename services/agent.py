import logging

import discord
from pydantic import BaseModel

from config.settings import settings

logger = logging.getLogger(__name__)


class AgentResult(BaseModel):
    summary: str
    topics: list[str]
    questions: list[str]
    action_items: list[str]


def _format_messages(messages: list[discord.Message]) -> str:
    lines: list[str] = []
    for msg in messages:
        tag = " [BOT]" if msg.author.bot else ""
        ts = msg.created_at.strftime("%Y-%m-%d %H:%M:%S UTC")
        lines.append(f"[{ts}] {msg.author.display_name}{tag}: {msg.content}")
    return "\n".join(lines)


async def run_agent(messages: list[discord.Message], prompt_text: str) -> AgentResult:
    """Dispatch to the configured LLM provider and return a structured summary."""
    provider = settings.llm_provider.lower()

    if provider == "anthropic":
        return await _run_anthropic(messages, prompt_text)
    if provider == "openai":
        return await _run_openai(messages, prompt_text)

    raise ValueError(
        f"Unknown LLM_PROVIDER '{settings.llm_provider}'. Supported values: 'anthropic', 'openai'."
    )


# ── Anthropic ─────────────────────────────────────────────────────────────────
# Uses tool_use with tool_choice forced — guarantees structured JSON output.

_ANTHROPIC_TOOL: dict = {
    "name": "create_summary",
    "description": "Produce a structured summary of a Discord conversation.",
    "input_schema": {
        "type": "object",
        "properties": {
            "summary": {
                "type": "string",
                "description": "Comprehensive narrative summary of the conversation.",
            },
            "topics": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Main topics discussed, one item per topic.",
            },
            "questions": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Questions raised during the conversation (explicit or implicit).",
            },
            "action_items": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Tasks, follow-ups, or action items identified.",
            },
        },
        "required": ["summary", "topics", "questions", "action_items"],
    },
}


async def _run_anthropic(messages: list[discord.Message], prompt_text: str) -> AgentResult:
    import anthropic

    if not settings.anthropic_api_key:
        raise RuntimeError("ANTHROPIC_API_KEY is not set.")

    client = anthropic.AsyncAnthropic(api_key=settings.anthropic_api_key)
    formatted = _format_messages(messages)

    logger.info("Sending %d messages to Anthropic (%s).", len(messages), settings.anthropic_model)

    response = await client.messages.create(
        model=settings.anthropic_model,
        max_tokens=2048,
        tools=[_ANTHROPIC_TOOL],
        tool_choice={"type": "tool", "name": "create_summary"},
        messages=[{"role": "user", "content": f"{prompt_text}\n\n---\n\nMessages:\n{formatted}"}],
    )

    for block in response.content:
        if block.type == "tool_use" and block.name == "create_summary":
            return AgentResult(**block.input)

    raise RuntimeError(
        f"Anthropic did not return a create_summary tool call. "
        f"Stop reason: {response.stop_reason}."
    )


# ── OpenAI ────────────────────────────────────────────────────────────────────
# Uses beta.chat.completions.parse() with a Pydantic model — native structured
# output, no manual JSON parsing. Requires openai>=1.40.0 and a model that
# supports structured outputs (gpt-4o, gpt-4o-mini, gpt-4-turbo, etc.).

async def _run_openai(messages: list[discord.Message], prompt_text: str) -> AgentResult:
    from openai import AsyncOpenAI

    if not settings.openai_api_key:
        raise RuntimeError("OPENAI_API_KEY is not set.")

    client = AsyncOpenAI(api_key=settings.openai_api_key)
    formatted = _format_messages(messages)

    logger.info("Sending %d messages to OpenAI (%s).", len(messages), settings.openai_model)

    response = await client.beta.chat.completions.parse(
        model=settings.openai_model,
        messages=[
            {"role": "system", "content": prompt_text},
            {"role": "user", "content": f"Messages:\n{formatted}"},
        ],
        response_format=AgentResult,
    )

    result = response.choices[0].message.parsed
    if result is None:
        raise RuntimeError("OpenAI returned no parsed output (model may have refused).")

    return result
