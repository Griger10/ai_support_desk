from fastapi import FastAPI

from ai_support_desk.api.lifespan import lifespan
from ai_support_desk.api.routers import health_router, support_request_router


def create_api() -> FastAPI:
    application = FastAPI(
        title="AI Support Desk API",
        version="1.0.0",
        lifespan=lifespan,
    )
    application.include_router(health_router)
    application.include_router(support_request_router)
    return application


app = create_api()
