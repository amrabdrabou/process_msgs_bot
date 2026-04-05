# process_msgs_bot

A trigger-based Discord bot that fetches new channel messages on demand, summarises them with an AI model, and posts structured results to **#summaries**.

## How it works

One slash command drives everything:

```
/process_msgs target_language:<string> [limit:<int>]
```

- **First run** on a channel: fetches the last `limit` messages (default 100).
- **Subsequent runs**: fetches only messages that arrived after the last processed one — fully incremental.
- Bot messages are included alongside human messages.
- The summary (topics, questions, action items) is posted to **#summaries**. The source channel receives only a short confirmation.

The bot works in every server it has been invited to.

## Stack

- **discord.py 2.x** — slash commands via `app_commands`, no real-time listeners
- **Anthropic Claude or OpenAI** — structured output, switchable via env var
- **PostgreSQL + SQLAlchemy 2.0 async** — messages, summaries, state, prompts
- **asyncpg** — async PostgreSQL driver

## Discord setup

### 1. Create the application

1. Go to **[discord.com/developers/applications](https://discord.com/developers/applications)** → **New Application**
2. Left sidebar → **Bot** → **Add Bot**
3. Under **Token** → **Reset Token** → copy it → `DISCORD_TOKEN`
4. Under **Privileged Gateway Intents**, enable **Message Content Intent**

### 2. Generate an invite URL

1. Left sidebar → **OAuth2** → **URL Generator**
2. Scopes: `bot`, `applications.commands`
3. Bot permissions: `Read Messages/View Channels`, `Send Messages`, `Read Message History`, `Manage Channels`
4. Copy the URL at the bottom

### 3. Invite the bot

Paste the URL in your browser, select a server, and authorise. Repeat for every server you want the bot in.

## Local setup

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # fill in all values
```

### Database

```bash
createdb process_msgs_bot

# Create tables
python -c "import asyncio; from db.session import init_db; asyncio.run(init_db())"

# Seed prompts (English, Swedish, German — idempotent, safe to re-run)
python scripts/seed_prompts.py
```

### Run

```bash
python main.py
```

On first startup with no `DISCORD_GUILD_ID` set, commands sync globally and appear in all invited servers within ~1 hour.

## Configuration

| Variable | Required | Description |
|----------|----------|-------------|
| `DISCORD_TOKEN` | Yes | Bot token from the Developer Portal |
| `DISCORD_GUILD_ID` | No | Restrict commands to one guild and sync instantly; omit for all servers |
| `DATABASE_URL` | Yes | Must use asyncpg driver: `postgresql+asyncpg://user:pass@host/db` |
| `LLM_PROVIDER` | No | `anthropic` (default) or `openai` |
| `ANTHROPIC_API_KEY` | If provider=anthropic | Anthropic API key |
| `ANTHROPIC_MODEL` | No | Default: `claude-sonnet-4-6` |
| `OPENAI_API_KEY` | If provider=openai | OpenAI API key |
| `OPENAI_MODEL` | No | Default: `gpt-4o` (must support structured outputs) |
| `DEFAULT_MESSAGE_LIMIT` | No | Messages fetched on first run. Default: `100` |

## Adding prompt languages

Prompts are stored in the `prompts` table — no code changes needed.

```sql
INSERT INTO prompts (name, language, text, active, created_at, updated_at)
VALUES ('default', 'French', 'Tu es un assistant...', true, now(), now());
```

Or add to `scripts/seed_prompts.py` and re-run it.
