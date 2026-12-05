from fastapi import FastAPI

from ai_support_desk.api.errors import register_error_handlers
from ai_support_desk.api.lifespan import lifespan
from ai_support_desk.api.middlewares import add_request_id
from ai_support_desk.api.routers import (
    health_router,
    support_request_router,
    chat_router,
    documents_router,
    metrics_router,
)
from ai_support_desk.observability.log import configure_application_logging


def create_api() -> FastAPI:
    application = FastAPI(
        title="AI Support Desk API",
        version="1.0.0",
        lifespan=lifespan,
    )
    application.middleware("http")(add_request_id)
    register_error_handlers(application)
    application.include_router(health_router)
    application.include_router(support_request_router)
    application.include_router(chat_router)
    application.include_router(documents_router)
    application.include_router(metrics_router)
    return application


configure_application_logging()
app = create_api()
