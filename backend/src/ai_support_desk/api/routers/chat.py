from typing import Annotated

from fastapi import APIRouter, Depends, status, Response

from ai_support_desk.api.di import get_container
from ai_support_desk.api.errors import ApiError
from ai_support_desk.api.schemas.chat import (
    ChatReplyRequest,
    ChatReplyResponse,
    ChatSessionCreatedResponse,
    ChatSessionResponse,
    ChatHistoryMessageResponse,
    ToolActionResponse,
)
from ai_support_desk.api.schemas.errors import ErrorResponse
from ai_support_desk.api.schemas.token_usage import TokenUsageResponse
from ai_support_desk.chat import ChatServiceError
from ai_support_desk.chat.errors import ChatSessionNotFoundError, ChatSessionConflictError
from ai_support_desk.di import ApplicationContainer

chat_router = APIRouter(tags=["chat"])


@chat_router.post(
    "/chat/sessions/{session_id}/messages",
    responses={
        status.HTTP_404_NOT_FOUND: {
            "model": ErrorResponse,
            "description": "Чат-сессия не найдена.",
        },
        status.HTTP_409_CONFLICT: {
            "model": ErrorResponse,
            "description": ("Состояние сессии не позволяет отправить сообщение."),
        },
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
    session_id: str,
    payload: ChatReplyRequest,
    container: Annotated[
        ApplicationContainer,
        Depends(get_container),
    ],
) -> ChatReplyResponse:
    """Добавляет сообщение в существующую сессию."""
    try:
        result = container.chat_service.reply(
            session_id=session_id,
            user_text=payload.message,
        )
    except ChatSessionNotFoundError as error:
        raise ApiError(
            status_code=status.HTTP_404_NOT_FOUND,
            code="chat_session_not_found",
            message="Чат-сессия не найдена.",
        ) from error
    except ChatSessionConflictError as error:
        raise ApiError(
            status_code=status.HTTP_409_CONFLICT,
            code="chat_session_conflict",
            message=str(error),
        ) from error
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
        requires_confirmation=result.requires_confirmation,
        summary_updated=result.summary_updated,
        has_summary=result.has_summary,
    )


@chat_router.post(
    "/chat/sessions",
    status_code=status.HTTP_201_CREATED,
)
def create_chat_session(
    container: Annotated[
        ApplicationContainer,
        Depends(get_container),
    ],
) -> ChatSessionCreatedResponse:
    session_id = container.chat_service.create_session()
    return ChatSessionCreatedResponse(session_id=session_id)


@chat_router.get(
    "/chat/sessions/{session_id}",
    responses={
        status.HTTP_404_NOT_FOUND: {
            "model": ErrorResponse,
            "description": "Чат-сессия не найдена.",
        },
    },
)
def get_chat_session(
    session_id: str,
    container: Annotated[
        ApplicationContainer,
        Depends(get_container),
    ],
) -> ChatSessionResponse:
    try:
        snapshot = container.chat_service.get_session(session_id)
    except ChatSessionNotFoundError as error:
        raise ApiError(
            status_code=status.HTTP_404_NOT_FOUND,
            code="chat_session_not_found",
            message="Чат-сессия не найдена.",
        ) from error

    return ChatSessionResponse(
        session_id=snapshot.session_id,
        messages=[
            ChatHistoryMessageResponse(
                role=message.role,
                content=message.content,
            )
            for message in snapshot.messages
        ],
        history_messages=snapshot.history_messages,
        has_summary=snapshot.has_summary,
        pending_confirmation=snapshot.pending_confirmation,
    )


@chat_router.delete(
    "/chat/sessions/{session_id}/messages",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={
        status.HTTP_404_NOT_FOUND: {
            "model": ErrorResponse,
            "description": "Чат-сессия не найдена.",
        },
    },
)
def clear_chat_session(
    session_id: str,
    container: Annotated[
        ApplicationContainer,
        Depends(get_container),
    ],
) -> Response:
    try:
        container.chat_service.clear_session(session_id)
    except ChatSessionNotFoundError as error:
        raise ApiError(
            status_code=status.HTTP_404_NOT_FOUND,
            code="chat_session_not_found",
            message="Чат-сессия не найдена.",
        ) from error

    return Response(status_code=status.HTTP_204_NO_CONTENT)


@chat_router.delete(
    "/chat/sessions/{session_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={
        status.HTTP_404_NOT_FOUND: {
            "model": ErrorResponse,
            "description": "Чат-сессия не найдена.",
        },
    },
)
def delete_chat_session(
    session_id: str,
    container: Annotated[
        ApplicationContainer,
        Depends(get_container),
    ],
) -> Response:
    try:
        container.chat_service.delete_session(session_id)
    except ChatSessionNotFoundError as error:
        raise ApiError(
            status_code=status.HTTP_404_NOT_FOUND,
            code="chat_session_not_found",
            message="Чат-сессия не найдена.",
        ) from error

    return Response(status_code=status.HTTP_204_NO_CONTENT)


@chat_router.post(
    "/chat/sessions/{session_id}/confirm",
    responses={
        status.HTTP_404_NOT_FOUND: {
            "model": ErrorResponse,
            "description": "Чат-сессия не найдена.",
        },
        status.HTTP_409_CONFLICT: {
            "model": ErrorResponse,
            "description": ("В сессии нет действия для подтверждения."),
        },
        status.HTTP_502_BAD_GATEWAY: {
            "model": ErrorResponse,
            "description": "Действие не выполнено.",
        },
    },
)
def confirm_chat_action(
    session_id: str,
    container: Annotated[
        ApplicationContainer,
        Depends(get_container),
    ],
) -> ToolActionResponse:
    try:
        result = container.chat_service.confirm_pending(session_id)
    except ChatSessionNotFoundError as error:
        raise ApiError(
            status_code=status.HTTP_404_NOT_FOUND,
            code="chat_session_not_found",
            message="Чат-сессия не найдена.",
        ) from error
    except ChatSessionConflictError as error:
        raise ApiError(
            status_code=status.HTTP_409_CONFLICT,
            code="chat_session_conflict",
            message=str(error),
        ) from error
    except ChatServiceError as error:
        raise ApiError(
            status_code=status.HTTP_502_BAD_GATEWAY,
            code="tool_confirmation_failed",
            message="Не удалось выполнить подтверждённое действие.",
        ) from error

    return ToolActionResponse(
        text=result.text,
        tool_name=result.audit.tool_name,
        status=result.audit.status,
        error_code=result.audit.error_code,
    )


@chat_router.post(
    "/chat/sessions/{session_id}/cancel",
    responses={
        status.HTTP_404_NOT_FOUND: {
            "model": ErrorResponse,
            "description": "Чат-сессия не найдена.",
        },
        status.HTTP_409_CONFLICT: {
            "model": ErrorResponse,
            "description": ("В сессии нет действия для отмены."),
        },
        status.HTTP_502_BAD_GATEWAY: {
            "model": ErrorResponse,
            "description": "Действие не отменено.",
        },
    },
)
def cancel_chat_action(
    session_id: str,
    container: Annotated[
        ApplicationContainer,
        Depends(get_container),
    ],
) -> ToolActionResponse:
    try:
        result = container.chat_service.cancel_pending(session_id)
    except ChatSessionNotFoundError as error:
        raise ApiError(
            status_code=status.HTTP_404_NOT_FOUND,
            code="chat_session_not_found",
            message="Чат-сессия не найдена.",
        ) from error
    except ChatSessionConflictError as error:
        raise ApiError(
            status_code=status.HTTP_409_CONFLICT,
            code="chat_session_conflict",
            message=str(error),
        ) from error
    except ChatServiceError as error:
        raise ApiError(
            status_code=status.HTTP_502_BAD_GATEWAY,
            code="tool_cancellation_failed",
            message="Не удалось отменить подготовленное действие.",
        ) from error

    return ToolActionResponse(
        text=result.text,
        tool_name=result.audit.tool_name,
        status=result.audit.status,
        error_code=result.audit.error_code,
    )
