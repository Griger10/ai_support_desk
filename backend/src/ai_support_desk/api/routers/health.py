from typing import TypedDict

from fastapi import APIRouter, status

health_router = APIRouter()


class HealthResponse(TypedDict):
    health: str


@health_router.get("/health", status_code=status.HTTP_200_OK)
def health() -> HealthResponse:
    return {"health": "ok"}
