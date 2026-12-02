from typing import Annotated

from fastapi import APIRouter, Depends, status

from ai_support_desk.api.di import get_container
from ai_support_desk.api.errors import ApiError
from ai_support_desk.api.schemas.chat import ChatReplyRequest, ChatReplyResponse
from ai_support_desk.api.schemas.errors import ErrorResponse
from ai_support_desk.api.schemas.token_usage import TokenUsageResponse
from ai_support_desk.chat import ChatServiceError
from ai_support_desk.di import ApplicationContainer

chat_router = APIRouter(tags=["chat"])


@chat_router.post(
    "/chat/reply",
    responses={
        status.HTTP_422_UNPROCESSABLE_CONTENT: {
            "model": ErrorResponse,
            "description": "Запрос не прошёл проверку.",
        },
        status.HTTP_502_BAD_GATEWAY: {
            "model": ErrorResponse,
            "description": "Ответ чата не получен.",
        },
    },
)
def reply_to_chat(
    payload: ChatReplyRequest,
    container: Annotated[
        ApplicationContainer,
        Depends(get_container),
    ],
) -> ChatReplyResponse:
    """Возвращает полный ответ чата без потоковой передачи."""
    try:
        result = container.chat_service.reply(
            session_id=payload.session_id,
            user_text=payload.message,
        )
    except ChatServiceError as error:
        raise ApiError(
            status_code=status.HTTP_502_BAD_GATEWAY,
            code="chat_reply_failed",
            message="Не удалось получить ответ чата.",
        ) from error

    return ChatReplyResponse(
        text=result.text,
        session_id=result.session_id,
        history_messages=result.history_messages,
        model=result.model,
        prompt_id=result.prompt_id,
        prompt_version=result.prompt_version,
        elapsed_seconds=result.elapsed_seconds,
        usage=TokenUsageResponse(
            prompt_tokens=result.prompt_tokens,
            completion_tokens=result.completion_tokens,
            total_tokens=result.total_tokens,
        ),
        tool_calls_count=result.tool_calls_count,
        tool_names=list(result.tool_names),
        summary_updated=result.summary_updated,
        has_summary=result.has_summary,
    )
