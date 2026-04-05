import logging
from dataclasses import dataclass

import anthropic
import discord

from config.settings import settings

logger = logging.getLogger(__name__)

# Tool schema forces the model to always return structured JSON.
# tool_choice: {type: "tool"} makes it mandatory — no prose fallback.
_SUMMARY_TOOL: dict = {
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


@dataclass
class AgentResult:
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
    """
    Send a batch of Discord messages to the Claude API and return a structured summary.

    Raises RuntimeError if the model does not call the expected tool.
    """
    client = anthropic.AsyncAnthropic(api_key=settings.anthropic_api_key)
    formatted = _format_messages(messages)
    user_content = f"{prompt_text}\n\n---\n\nMessages:\n{formatted}"

    logger.info(
        "Sending %d messages to %s for summarisation.", len(messages), settings.anthropic_model
    )

    response = await client.messages.create(
        model=settings.anthropic_model,
        max_tokens=2048,
        tools=[_SUMMARY_TOOL],
        tool_choice={"type": "tool", "name": "create_summary"},
        messages=[{"role": "user", "content": user_content}],
    )

    for block in response.content:
        if block.type == "tool_use" and block.name == "create_summary":
            data = block.input
            return AgentResult(
                summary=data["summary"],
                topics=data["topics"],
                questions=data["questions"],
                action_items=data["action_items"],
            )

    raise RuntimeError(
        "Claude did not return a create_summary tool call. "
        f"Stop reason: {response.stop_reason}. Content: {response.content}"
    )
