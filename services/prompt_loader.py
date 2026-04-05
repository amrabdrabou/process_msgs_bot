import logging

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from models.models import Prompt

logger = logging.getLogger(__name__)

# Used only when the database has no matching prompt at all.
_HARDCODED_FALLBACK = (
    "You are a helpful assistant that summarizes Discord conversations.\n\n"
    "The messages may be written in Swedish or mixed languages.\n"
    "Your response MUST be in {language}.\n\n"
    "Be concise but thorough. Do not invent information not present in the messages."
)


async def load_prompt(session: AsyncSession, target_language: str) -> str:
    """
    Return the text of the best matching active prompt for target_language.

    Selection order:
      1. Active prompt whose language matches target_language (case-insensitive)
      2. Active prompt named 'default' (any language) — language placeholder replaced
      3. Hardcoded fallback — logged as a warning
    """
    # 1. Language-specific match
    stmt = (
        select(Prompt)
        .where(
            func.lower(Prompt.language) == target_language.lower(),
            Prompt.active.is_(True),
        )
        .order_by(Prompt.id.desc())
        .limit(1)
    )
    result = await session.execute(stmt)
    prompt = result.scalar_one_or_none()
    if prompt:
        return prompt.text

    # 2. Generic 'default' prompt — substitute {language} if the author left a placeholder
    stmt = (
        select(Prompt)
        .where(Prompt.name == "default", Prompt.active.is_(True))
        .order_by(Prompt.id.desc())
        .limit(1)
    )
    result = await session.execute(stmt)
    prompt = result.scalar_one_or_none()
    if prompt:
        logger.warning(
            "No prompt for language '%s' found; using default prompt.", target_language
        )
        return prompt.text.replace("{language}", target_language)

    # 3. Last resort
    logger.warning(
        "No prompts in database for language '%s'; using hardcoded fallback.", target_language
    )
    return _HARDCODED_FALLBACK.replace("{language}", target_language)
