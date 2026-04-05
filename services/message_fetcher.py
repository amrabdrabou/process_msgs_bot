import logging
from datetime import datetime, timezone

import discord
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from models.models import DiscordMessage

logger = logging.getLogger(__name__)


async def fetch_new_messages(
    channel: discord.TextChannel,
    last_processed_message_id: int | None,
    limit: int,
) -> list[discord.Message]:
    """
    Return Discord messages in chronological order (oldest first).

    Incremental run:  fetch everything after last_processed_message_id (no limit).
    First run:        fetch the most recent `limit` messages.
    """
    messages: list[discord.Message] = []

    if last_processed_message_id is not None:
        # discord.py returns messages oldest-first when `after` is given
        async for msg in channel.history(
            limit=None,
            after=discord.Object(id=last_processed_message_id),
            oldest_first=True,
        ):
            messages.append(msg)
        logger.info(
            "Incremental fetch: %d messages from #%s (after id=%d)",
            len(messages),
            channel.name,
            last_processed_message_id,
        )
    else:
        # history() with no `after` returns newest-first; reverse for chronological order
        async for msg in channel.history(limit=limit):
            messages.append(msg)
        messages.reverse()
        logger.info(
            "First-run fetch: %d messages from #%s (limit=%d)",
            len(messages),
            channel.name,
            limit,
        )

    return messages


async def store_messages(
    session: AsyncSession,
    messages: list[discord.Message],
    guild_id: int,
    channel_id: int,
) -> int:
    """
    Bulk-insert messages into discord_messages, skipping any that already exist.
    Returns the number of rows actually inserted (approximate; ON CONFLICT suppresses errors).
    """
    rows = [
        {
            "id": msg.id,
            "channel_id": channel_id,
            "guild_id": guild_id,
            "author_id": msg.author.id,
            "author_name": msg.author.display_name,
            "is_bot": msg.author.bot,
            "content": msg.content,
            "discord_created_at": msg.created_at,
            "fetched_at": datetime.now(timezone.utc),
        }
        for msg in messages
        if msg.content.strip()  # skip system messages / pure-attachment posts
    ]

    if not rows:
        return 0

    stmt = pg_insert(DiscordMessage).values(rows).on_conflict_do_nothing(index_elements=["id"])
    await session.execute(stmt)
    logger.info("Stored %d messages for channel %d", len(rows), channel_id)
    return len(rows)
