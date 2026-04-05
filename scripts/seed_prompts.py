"""
Seed initial prompts into the database.

Usage (from the project root):
    python scripts/seed_prompts.py
"""

import asyncio
import os
import sys
from datetime import datetime, timezone

# Allow running directly from the project root without installing the package
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy.dialects.postgresql import insert as pg_insert

from db.session import AsyncSessionFactory, init_db
from models.models import Prompt

PROMPTS = [
    {
        "name": "default",
        "language": "English",
        "text": (
            "You are a helpful assistant that summarises Discord conversations.\n\n"
            "The messages you receive may be written in Swedish or mixed languages.\n"
            "Your output MUST be in English.\n\n"
            "Analyse the conversation carefully and identify:\n"
            "- The main topics discussed\n"
            "- Questions raised (explicit or implicit)\n"
            "- Action items, tasks, or follow-ups mentioned\n\n"
            "Be concise and accurate. Do not invent information not present in the messages."
        ),
    },
    {
        "name": "default",
        "language": "Swedish",
        "text": (
            "Du är en hjälpsam assistent som sammanfattar Discord-konversationer.\n\n"
            "Meddelandena kan vara skrivna på svenska eller på blandade språk.\n"
            "Ditt svar MÅSTE vara på svenska.\n\n"
            "Analysera konversationen noggrant och identifiera:\n"
            "- Huvudämnen som diskuterats\n"
            "- Frågor som ställts (explicita eller implicita)\n"
            "- Åtgärdspunkter, uppgifter eller uppföljningar som nämnts\n\n"
            "Var kortfattad och korrekt. Hitta inte på information som inte finns i meddelandena."
        ),
    },
    {
        "name": "default",
        "language": "German",
        "text": (
            "Du bist ein hilfreicher Assistent, der Discord-Konversationen zusammenfasst.\n\n"
            "Die Nachrichten können auf Schwedisch oder in gemischten Sprachen verfasst sein.\n"
            "Deine Antwort MUSS auf Deutsch sein.\n\n"
            "Analysiere das Gespräch sorgfältig und identifiziere:\n"
            "- Die wichtigsten besprochenen Themen\n"
            "- Gestellte Fragen (explizit oder implizit)\n"
            "- Aktionspunkte, Aufgaben oder Folgemaßnahmen\n\n"
            "Sei prägnant und genau. Erfinde keine Informationen, "
            "die nicht in den Nachrichten enthalten sind."
        ),
    },
]


async def seed() -> None:
    await init_db()
    async with AsyncSessionFactory() as session:
        async with session.begin():
            now = datetime.now(timezone.utc)
            for p in PROMPTS:
                stmt = (
                    pg_insert(Prompt)
                    .values(
                        name=p["name"],
                        language=p["language"],
                        text=p["text"],
                        active=True,
                        created_at=now,
                        updated_at=now,
                    )
                    .on_conflict_do_update(
                        constraint="uq_prompt_name_language",
                        set_={
                            "text": p["text"],
                            "active": True,
                            "updated_at": now,
                        },
                    )
                )
                await session.execute(stmt)

    print(f"Seeded {len(PROMPTS)} prompt(s) successfully.")
    for p in PROMPTS:
        print(f"  • {p['name']} / {p['language']}")


if __name__ == "__main__":
    asyncio.run(seed())
