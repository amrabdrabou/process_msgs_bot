"""
Database schema design rationale
─────────────────────────────────
discord_messages
  Primary key = Discord snowflake ID (bigint). Snowflakes are globally unique per
  message, so using them as PK gives free deduplication via INSERT … ON CONFLICT DO NOTHING.
  Index on (channel_id, discord_created_at) supports range queries for incremental fetches.

channel_state
  One row per channel. Tracks the highest message ID we have fully processed so that
  the next run knows exactly where to resume. UPSERT on channel_id keeps it idempotent.

summaries
  Append-only log of every summarisation run. Stores raw LLM output (topics / questions /
  action_items) as JSONB so callers never have to re-parse. Linked to channel via channel_id.

prompts
  Dynamic prompt store. One active row per (name, language) pair. The bot selects the
  prompt that matches target_language; falls back to a 'default' prompt if none found.
  UNIQUE(name, language) prevents accidental duplicates.
"""

from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    Index,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class DiscordMessage(Base):
    __tablename__ = "discord_messages"

    # Discord snowflake — unique globally, used as natural PK
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    channel_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    guild_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    author_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    author_name: Mapped[str] = mapped_column(String(200), nullable=False)
    is_bot: Mapped[bool] = mapped_column(Boolean, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    discord_created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    fetched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    __table_args__ = (
        # Fast lookup of all messages in a channel, ordered by time
        Index("ix_discord_messages_channel_time", "channel_id", "discord_created_at"),
    )


class ChannelState(Base):
    __tablename__ = "channel_state"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    channel_id: Mapped[int] = mapped_column(BigInteger, unique=True, nullable=False)
    guild_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # The Discord message ID of the last message included in any processed batch.
    # Next run fetches messages strictly after this ID.
    last_processed_message_id: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True)
    last_processed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )


class Summary(Base):
    __tablename__ = "summaries"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    channel_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    guild_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    target_language: Mapped[str] = mapped_column(String(50), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    topics: Mapped[list] = mapped_column(JSON, nullable=False)
    questions: Mapped[list] = mapped_column(JSON, nullable=False)
    action_items: Mapped[list] = mapped_column(JSON, nullable=False)
    message_count: Mapped[int] = mapped_column(Integer, nullable=False)
    first_message_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    last_message_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    __table_args__ = (Index("ix_summaries_channel_id", "channel_id"),)


class Prompt(Base):
    __tablename__ = "prompts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    # Case-insensitive match is done in application code (lower()).
    # Store canonical casing: "English", "Swedish", "German", etc.
    language: Mapped[str] = mapped_column(String(50), nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    __table_args__ = (
        UniqueConstraint("name", "language", name="uq_prompt_name_language"),
        Index("ix_prompts_language_active", "language", "active"),
    )
