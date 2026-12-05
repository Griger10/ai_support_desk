from typing import Annotated

from fastapi import APIRouter, Depends, Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from ai_support_desk.api.di import get_container
from ai_support_desk.di import ApplicationContainer

metrics_router = APIRouter()


@metrics_router.get("/metrics", include_in_schema=False)
def read_metrics(
    container: Annotated[
        ApplicationContainer,
        Depends(get_container),
    ],
) -> Response:
    content = generate_latest(container.llm_observer.registry)
    return Response(
        content=content,
        media_type=CONTENT_TYPE_LATEST,
    )
