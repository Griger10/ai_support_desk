from ai_support_desk.api.routers.chat import chat_router
from ai_support_desk.api.routers.documents import documents_router
from ai_support_desk.api.routers.health import health_router
from ai_support_desk.api.routers.metrics import metrics_router
from ai_support_desk.api.routers.support_requests import support_request_router

__all__ = [
    "chat_router",
    "documents_router",
    "health_router",
    "metrics_router",
    "support_request_router",
]
