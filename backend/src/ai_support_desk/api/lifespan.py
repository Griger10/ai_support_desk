from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from dotenv import load_dotenv
from fastapi import FastAPI

from ai_support_desk.di import build_application
from ai_support_desk.shared import Settings


@asynccontextmanager
async def lifespan(
    application: FastAPI,
) -> AsyncIterator[None]:
    load_dotenv(verbose=True)
    settings = Settings()
    container = build_application(settings)
    application.state.container = container

    try:
        yield
    finally:
        container.close()
