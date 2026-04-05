# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Commands

```bash
# Install dependencies
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# Copy and fill in secrets
cp .env.example .env

# Create DB tables (safe to run multiple times)
python -c "import asyncio; from db.session import init_db; asyncio.run(init_db())"

# Seed prompts — idempotent, safe to re-run after adding languages
python scripts/seed_prompts.py

# Run the bot
python main.py
```

No test runner or linter config is set up; use standard Python conventions.

## Environment variables

| Variable | Required | Description |
|----------|----------|-------------|
| `DISCORD_TOKEN` | Yes | Bot token from the Developer Portal |
| `DISCORD_GUILD_ID` | No | Sync commands to one guild instantly; omit for global (≤1 hour) |
| `DATABASE_URL` | Yes | Must use asyncpg driver: `postgresql+asyncpg://user:pass@host/db` |
| `LLM_PROVIDER` | No | `anthropic` (default) or `openai` |
| `ANTHROPIC_API_KEY` | If provider=anthropic | Anthropic API key |
| `ANTHROPIC_MODEL` | No | Default: `claude-sonnet-4-6` |
| `OPENAI_API_KEY` | If provider=openai | OpenAI API key |
| `OPENAI_MODEL` | No | Default: `gpt-4o` (must support structured outputs) |
| `DEFAULT_MESSAGE_LIMIT` | No | Messages fetched on first run. Default: `100` |

## Architecture

**Trigger-based, not event-driven.** The bot has a single slash command `/process_msgs`. There is no `on_message` listener.

### Request lifecycle

```
/process_msgs target_language limit
       │
       ├─ Phase 1 (DB read):   load ChannelState + Prompt
       │
       ├─ Phase 2 (Discord):   channel.history() — incremental or first-run
       │
       ├─ Phase 3 (Anthropic): run_agent() — tool_use forces structured JSON
       │
       ├─ Phase 4 (DB write):  store_messages + Summary + ChannelState (one transaction)
       │
       └─ Phase 5 (Discord):   publish_summary() → #summaries channel
```

The AI call (Phase 3) is deliberately outside any database transaction to avoid long-lived connections.

### Key design decisions

- **`discord_messages.id` is the Discord snowflake PK** — natural dedup; `INSERT … ON CONFLICT DO NOTHING` is the idempotency mechanism.
- **ChannelState uses UPSERT** (`ON CONFLICT DO UPDATE`) on `channel_id` — safe to call multiple times.
- **Incremental fetch**: `channel.history(after=discord.Object(id=last_id), oldest_first=True)` with no limit. First run uses the `limit` parameter.
- **`last_processed_message_id`** is set from the raw Discord list before content filtering, so attachment-only messages still advance the cursor.
- **Prompt selection**: case-insensitive language match → `name='default'` fallback → hardcoded string. DB stores canonical casing ("English", "Swedish", etc.).
- **Anthropic tool_use** with `tool_choice: {type: "tool", name: "create_summary"}` — guarantees structured output, no JSON parsing.
- **Command sync**: if `DISCORD_GUILD_ID` is set, commands sync to that guild instantly via `setup_hook`. Omit for global sync (up to 1 hour).

### Module map

| Path | Responsibility |
|------|---------------|
| `main.py` | Bot subclass, `setup_hook`, event loop entry |
| `config/settings.py` | Pydantic-settings, reads `.env` |
| `models/models.py` | All SQLAlchemy 2.0 ORM models + schema rationale |
| `db/session.py` | Async engine, session factory, `init_db()` |
| `bot/commands.py` | `ProcessMsgsCog` — the single slash command + private helpers |
| `services/message_fetcher.py` | `fetch_new_messages`, `store_messages` |
| `services/agent.py` | Anthropic API call, returns `AgentResult` dataclass |
| `services/prompt_loader.py` | Selects active prompt from DB with fallback chain |
| `services/summary_publisher.py` | Finds/creates `#summaries`, formats and sends output |
| `scripts/seed_prompts.py` | Prompt seeding script (idempotent, run from project root) |

### Database tables

| Table | Purpose |
|-------|---------|
| `discord_messages` | Every fetched message; PK = Discord snowflake |
| `channel_state` | One row per channel; tracks `last_processed_message_id` |
| `summaries` | Append-only log of LLM results per run |
| `prompts` | Dynamic prompt store; `UNIQUE(name, language)` |

### Adding a prompt for a new language

Add an entry to `scripts/seed_prompts.py` and re-run it, or insert directly:

```sql
INSERT INTO prompts (name, language, text, active, created_at, updated_at)
VALUES ('default', 'French', '...prompt text...', true, now(), now());
```
