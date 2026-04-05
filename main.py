import asyncio
import logging

import discord
from discord.ext import commands

from bot.commands import ProcessMsgsCog
from config.settings import settings
from db.session import init_db

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


class ProcessMsgsBot(commands.Bot):
    async def setup_hook(self) -> None:
        """Called once after login, before on_ready. Ideal for one-time initialisation."""
        await self.add_cog(ProcessMsgsCog(self))

        if settings.discord_guild_id:
            guild = discord.Object(id=settings.discord_guild_id)
            # Copy global commands to the target guild for instant availability
            self.tree.copy_global_to(guild=guild)
            synced = await self.tree.sync(guild=guild)
            logger.info("Synced %d command(s) to guild %d.", len(synced), settings.discord_guild_id)
        else:
            synced = await self.tree.sync()
            logger.info(
                "Synced %d command(s) globally (may take up to 1 hour to propagate).",
                len(synced),
            )

    async def on_ready(self) -> None:
        logger.info("Logged in as %s (id=%d)", self.user, self.user.id)


async def main() -> None:
    await init_db()
    logger.info("Database tables verified/created.")

    intents = discord.Intents.default()
    intents.message_content = True  # required to read message text via channel.history()
    intents.guilds = True

    bot = ProcessMsgsBot(command_prefix="!", intents=intents)

    async with bot:
        await bot.start(settings.discord_token)


if __name__ == "__main__":
    asyncio.run(main())
