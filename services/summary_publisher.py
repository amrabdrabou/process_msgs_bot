import logging

import discord

from services.agent import AgentResult

logger = logging.getLogger(__name__)

SUMMARIES_CHANNEL_NAME = "summaries"
DISCORD_MSG_LIMIT = 2000


async def get_or_create_summaries_channel(guild: discord.Guild) -> discord.TextChannel:
    """
    Return the #summaries channel. Create it if it doesn't exist.
    Raises RuntimeError if it doesn't exist and the bot lacks Manage Channels permission.
    """
    channel = discord.utils.get(guild.text_channels, name=SUMMARIES_CHANNEL_NAME)
    if channel:
        return channel

    logger.info("'#summaries' not found in '%s'; attempting to create it.", guild.name)
    try:
        channel = await guild.create_text_channel(
            SUMMARIES_CHANNEL_NAME,
            reason="Auto-created by process_msgs_bot for summaries output.",
        )
        logger.info("Created #summaries in '%s'.", guild.name)
        return channel
    except discord.Forbidden:
        raise RuntimeError(
            "#summaries does not exist and the bot lacks 'Manage Channels' permission. "
            "Create the channel manually or grant the permission."
        )


def _build_summary_message(source_channel_name: str, result: AgentResult) -> str:
    def bullet_list(items: list[str]) -> str:
        return "\n".join(f"• {item}" for item in items) if items else "_None identified._"

    return (
        f"## Summary from #{source_channel_name}\n\n"
        f"**Summary**\n{result.summary}\n\n"
        f"**Topics**\n{bullet_list(result.topics)}\n\n"
        f"**Questions**\n{bullet_list(result.questions)}\n\n"
        f"**Action Items**\n{bullet_list(result.action_items)}"
    )


async def publish_summary(
    guild: discord.Guild,
    source_channel_name: str,
    result: AgentResult,
) -> None:
    """Send the formatted summary to #summaries, chunking if it exceeds Discord's 2000-char limit."""
    summaries_channel = await get_or_create_summaries_channel(guild)
    message = _build_summary_message(source_channel_name, result)

    # Send in chunks to respect Discord's message length limit
    while message:
        chunk, message = message[:DISCORD_MSG_LIMIT], message[DISCORD_MSG_LIMIT:]
        await summaries_channel.send(chunk)
