"""Script to initialize database baseline data and superuser from environment (.env)."""

import asyncio

from backend.app.core.config import get_settings
from backend.app.core.logging import configure_logging, get_logger
from backend.app.db.init_db import init_initial_superuser, init_initial_users
from backend.app.db.session import close_db_engine, get_session_factory

logger = get_logger(__name__)


async def main() -> None:
    settings = get_settings()
    configure_logging(settings.LOG_LEVEL)
    logger.info("Initializing baseline database data...")
    session_factory = get_session_factory(settings)
    async with session_factory() as session:
        await init_initial_superuser(session, settings)
        await init_initial_users(session, settings)
    await close_db_engine()
    logger.info("Database baseline data initialization complete.")


if __name__ == "__main__":
    asyncio.run(main())
