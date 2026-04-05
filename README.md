# process_msgs_bot

A trigger-based Discord bot that fetches new channel messages on demand, summarises them with Claude, and posts structured results to **#summaries**.

## How it works

One slash command drives everything:

```
/process_msgs target_language:<string> [limit:<int>]
```

- **First run** on a channel: fetches the last `limit` messages (default 100).
- **Subsequent runs**: fetches only messages that arrived after the last processed one — fully incremental.
- Bot messages are included alongside human messages.
- The summary (topics, questions, action items) is posted to **#summaries**. The source channel receives only a short confirmation.

## Stack

- **discord.py 2.x** — slash commands via `app_commands`, no real-time listeners
- **Anthropic Claude** — structured output via tool_use
- **PostgreSQL + SQLAlchemy 2.0 async** — messages, summaries, state, prompts
- **asyncpg** — async PostgreSQL driver

## Setup

### 1. Discord Developer Portal

1. [discord.com/developers/applications](https://discord.com/developers/applications) → **New Application → Bot → Add Bot**
2. Copy the **Token** → `DISCORD_TOKEN`
3. Enable **Message Content Intent** under *Privileged Gateway Intents*
4. **OAuth2 → URL Generator** — scopes: `bot`, `applications.commands`; permissions: `Read Messages/View Channels`, `Send Messages`, `Read Message History`, `Manage Channels`
5. Open the generated URL to invite the bot to your server
6. Right-click your server → **Copy Server ID** → `DISCORD_GUILD_ID` (requires Developer Mode in Discord settings)

### 2. Local environment

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # fill in all values
```

### 3. Database

```bash
createdb process_msgs_bot

# Create tables
python -c "import asyncio; from db.session import init_db; asyncio.run(init_db())"

# Seed prompts (English, Swedish, German — idempotent, safe to re-run)
python scripts/seed_prompts.py
```

### 4. Run

```bash
python main.py
```

Slash commands sync to your guild on startup (instant when `DISCORD_GUILD_ID` is set).

## Configuration

| Variable | Required | Description |
|----------|----------|-------------|
| `DISCORD_TOKEN` | Yes | Bot token from the Developer Portal |
| `DISCORD_GUILD_ID` | No | Sync commands to one guild instantly; omit for global (≤1 hour) |
| `DATABASE_URL` | Yes | `postgresql+asyncpg://user:pass@host:5432/dbname` |
| `ANTHROPIC_API_KEY` | Yes | Anthropic API key |
| `ANTHROPIC_MODEL` | No | Default: `claude-sonnet-4-6` |
| `DEFAULT_MESSAGE_LIMIT` | No | Default: `100` |

## Adding prompt languages

Prompts are stored in the `prompts` table — no code changes needed.

```sql
INSERT INTO prompts (name, language, text, active, created_at, updated_at)
VALUES ('default', 'French', 'Tu es un assistant...', true, now(), now());
```

Or add to `scripts/seed_prompts.py` and re-run it.
