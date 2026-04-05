import logging
from datetime import datetime, timezone

import discord
from discord import app_commands
from discord.ext import commands
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from config.settings import settings
from db.session import AsyncSessionFactory
from models.models import ChannelState, Summary
from services.agent import run_agent
from services.message_fetcher import fetch_new_messages, store_messages
from services.prompt_loader import load_prompt
from services.summary_publisher import publish_summary

logger = logging.getLogger(__name__)


class ProcessMsgsCog(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @app_commands.command(
        name="process_msgs",
        description="Summarise new messages in this channel and post to #summaries.",
    )
    @app_commands.describe(
        target_language="Language for the summary output (e.g. English, Swedish, German).",
        limit="Messages to fetch on first run (default 100). Ignored on subsequent runs.",
    )
    async def process_msgs(
        self,
        interaction: discord.Interaction,
        target_language: str,
        limit: app_commands.Range[int, 1, 1000] = 100,
    ) -> None:
        # Defer immediately — processing takes several seconds
        await interaction.response.defer()

        channel = interaction.channel
        guild = interaction.guild

        if not isinstance(channel, discord.TextChannel) or guild is None:
            await interaction.followup.send(
                "This command must be used inside a server text channel.", ephemeral=True
            )
            return

        try:
            # ── Phase 1: Read channel state and prompt (fast DB reads) ──────────
            async with AsyncSessionFactory() as session:
                state = await _get_channel_state(session, channel.id)
                last_id = state.last_processed_message_id if state else None
                prompt_text = await load_prompt(session, target_language)

            # ── Phase 2: Fetch from Discord (no DB connection held) ───────────
            all_messages = await fetch_new_messages(
                channel,
                last_processed_message_id=last_id,
                limit=limit if limit is not None else settings.default_message_limit,
            )

            if not all_messages:
                await interaction.followup.send("No new messages to process.")
                return

            # Track state by the true last Discord message, regardless of content
            new_last_id = all_messages[-1].id

            # Only send messages that have actual text to the LLM
            processable = [m for m in all_messages if m.content.strip()]
            if not processable:
                await interaction.followup.send(
                    f"Found {len(all_messages)} new message(s) but none have text content "
                    "(attachments/embeds only). State advanced."
                )
                async with AsyncSessionFactory() as session:
                    async with session.begin():
                        await _upsert_channel_state(session, channel.id, guild.id, new_last_id)
                return

            # ── Phase 3: Call the AI (slow; no DB connection held) ────────────
            result = await run_agent(processable, prompt_text)

            # ── Phase 4: Persist everything in a single transaction ───────────
            async with AsyncSessionFactory() as session:
                async with session.begin():
                    await store_messages(session, processable, guild.id, channel.id)
                    _add_summary(
                        session,
                        channel_id=channel.id,
                        guild_id=guild.id,
                        target_language=target_language,
                        result=result,
                        message_count=len(processable),
                        first_message_id=processable[0].id,
                        last_message_id=processable[-1].id,
                    )
                    await _upsert_channel_state(session, channel.id, guild.id, new_last_id)

            # ── Phase 5: Post to #summaries (Discord op; outside transaction) ──
            await publish_summary(guild, channel.name, result)

            await interaction.followup.send(
                f"Processed **{len(processable)}** message(s). Summary sent to #summaries."
            )

        except RuntimeError as exc:
            logger.error("process_msgs RuntimeError: %s", exc)
            await interaction.followup.send(f"Error: {exc}")
        except Exception as exc:
            logger.exception("Unexpected error in process_msgs: %s", exc)
            await interaction.followup.send(
                "An unexpected error occurred. Check the bot logs for details."
            )


# ── Helpers ───────────────────────────────────────────────────────────────────


async def _get_channel_state(session, channel_id: int) -> ChannelState | None:
    stmt = select(ChannelState).where(ChannelState.channel_id == channel_id)
    result = await session.execute(stmt)
    return result.scalar_one_or_none()


def _add_summary(
    session,
    *,
    channel_id: int,
    guild_id: int,
    target_language: str,
    result,
    message_count: int,
    first_message_id: int,
    last_message_id: int,
) -> None:
    session.add(
        Summary(
            channel_id=channel_id,
            guild_id=guild_id,
            target_language=target_language,
            summary=result.summary,
            topics=result.topics,
            questions=result.questions,
            action_items=result.action_items,
            message_count=message_count,
            first_message_id=first_message_id,
            last_message_id=last_message_id,
            created_at=datetime.now(timezone.utc),
        )
    )


async def _upsert_channel_state(
    session, channel_id: int, guild_id: int, last_message_id: int
) -> None:
    now = datetime.now(timezone.utc)
    stmt = (
        pg_insert(ChannelState)
        .values(
            channel_id=channel_id,
            guild_id=guild_id,
            last_processed_message_id=last_message_id,
            last_processed_at=now,
            created_at=now,
            updated_at=now,
        )
        .on_conflict_do_update(
            index_elements=["channel_id"],
            set_={
                "last_processed_message_id": last_message_id,
                "last_processed_at": now,
                "updated_at": now,
            },
        )
    )
    await session.execute(stmt)
