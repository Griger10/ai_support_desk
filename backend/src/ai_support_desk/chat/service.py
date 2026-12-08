import json
from collections.abc import Generator
from time import monotonic, perf_counter
from typing import Literal
from uuid import uuid4

from ai_support_desk.chat import (
    ChatHistoryMessage,
    ChatReply,
    ChatServiceError,
    ChatSession,
    ChatSessionConflictError,
    ChatSessionNotFoundError,
    ChatSessionSnapshot,
    ChatStreamCompleted,
    ChatTextDelta,
    ChatStreamEvent,
    ToolActionReply,
)
from ai_support_desk.conversation import ConversationSummaryService, ConversationSummaryError
from ai_support_desk.history import ChatHistoryError, SlidingWindowHistory
from ai_support_desk.llm import Message, ToolLoopStreamCompleted, ToolLoopTextDelta
from ai_support_desk.prompts.support_chat import SUPPORT_CHAT_PROMPT
from ai_support_desk.prompts.template import PromptTemplate
from ai_support_desk.tools import BoundedToolLoop, ToolLoopError
from ai_support_desk.chat.errors import ChatStreamTimeoutError
from ai_support_desk.chat.session_client import SessionClient
import contextlib


class ChatService:
    def __init__(
        self,
        tool_loop: BoundedToolLoop,
        history_policy: SlidingWindowHistory,
        summary_service: ConversationSummaryService,
        session_client: SessionClient,
        prompt: PromptTemplate = SUPPORT_CHAT_PROMPT,
        *,
        stream_timeout_seconds: float = 60.0,
    ) -> None:
        self._tool_loop = tool_loop
        self._history_policy = history_policy
        self._summary_service = summary_service
        self._chat_instruction = prompt.render()
        self._prompt = prompt
        self._session_client = session_client
        self._stream_timeout_seconds = stream_timeout_seconds

    def reply(self, session_id: str, user_text: str) -> ChatReply:
        result: ChatReply | None = None

        for event in self.stream_reply(session_id, user_text):
            if isinstance(event, ChatStreamCompleted):
                result = event.result

        if result is None:
            raise ChatServiceError("Поток завершился без итогового результата.")

        return result

    def stream_deadline(self) -> float:
        return monotonic() + self._stream_timeout_seconds

    def stream_reply(
        self,
        session_id: str,
        user_text: str,
        *,
        deadline: float | None = None,
    ) -> Generator[ChatStreamEvent]:
        if deadline is None:
            deadline = self.stream_deadline()
        session_key = self._normalize_session_id(session_id)

        text = user_text.strip()
        if not text:
            raise ChatServiceError("Сообщение не должно быть пустым.")

        with self._session_client.edit_session(session_key, deadline=deadline) as edit:
            session = self._require_session(edit.session)
            if session.pending_confirmation_id is not None:
                raise ChatSessionConflictError(
                    "Сначала подтвердите или отмените подготовленное действие."
                )
            developer_message = self._build_developer_message()
            user_message = self._build_user_message(text)
            summary_message = self._build_summary_message(session.summary)
            context_messages = [summary_message] if summary_message is not None else []

            try:
                prepared = self._history_policy.prepare(
                    developer_message=developer_message,
                    history=session.messages,
                    user_message=user_message,
                    context_messages=context_messages,
                )
            except ChatHistoryError as error:
                raise ChatServiceError(f"Не удалось подготовить историю: {error}") from error

            self._check_stream_deadline(deadline)
            started_at = perf_counter()
            new_summary = session.summary
            summary_updated = False

            if prepared.removed_history_messages > 0:
                try:
                    new_summary = self._summary_service.summarize(
                        previous_summary=session.summary,
                        messages=session.messages,
                    )
                except ConversationSummaryError as error:
                    self._check_stream_deadline(deadline)
                    raise ChatServiceError(f"Не удалось сократить историю: {error}") from error

                self._check_stream_deadline(deadline)
                summary_updated = True
                summary_message = self._build_summary_message(new_summary)
                if summary_message is None:
                    raise ChatServiceError("Не удалось подготовить новое summary.")

                try:
                    prepared = self._history_policy.prepare(
                        developer_message=developer_message,
                        history=[],
                        user_message=user_message,
                        context_messages=[summary_message],
                    )
                except ChatHistoryError as error:
                    raise ChatServiceError(
                        f"Новое summary не помещается в бюджет: {error}"
                    ) from error

            try:
                loop_completed: ToolLoopStreamCompleted | None = None

                self._check_stream_deadline(deadline)
                tool_stream = self._tool_loop.stream(prepared.messages, deadline=deadline)
                with contextlib.closing(tool_stream) as events:
                    for event in events:
                        if isinstance(event, ToolLoopStreamCompleted):
                            loop_completed = event
                        self._check_stream_deadline(deadline)
                        if isinstance(event, ToolLoopTextDelta):
                            yield ChatTextDelta(text=event.text)
                            self._check_stream_deadline(deadline)
            except ChatStreamTimeoutError:
                if loop_completed is not None and loop_completed.result.confirmation is not None:
                    self._cancel_confirmation(loop_completed.result.confirmation.confirmation_id)
                raise
            except ToolLoopError as error:
                self._check_stream_deadline(deadline)
                raise ChatServiceError(f"Не удалось получить ответ: {error}") from error

            if loop_completed is None:
                raise ChatServiceError("Поток завершился без итогового результата.")

            loop_result = loop_completed.result
            elapsed_seconds = perf_counter() - started_at
            reply_text = self._validate_reply(loop_result.text)

            if loop_result.confirmation is not None:
                session.pending_confirmation_id = loop_result.confirmation.confirmation_id
            assistant_message: Message = {
                "role": "assistant",
                "content": reply_text,
            }

            if summary_updated:
                session.summary = new_summary
                session.messages = [user_message, assistant_message]
            else:
                session.messages.extend([user_message, assistant_message])

            history_messages = len(session.messages)

            result = ChatReply(
                text=reply_text,
                session_id=session_key,
                history_messages=history_messages,
                context_history_messages=prepared.context_history_messages,
                removed_history_messages=prepared.removed_history_messages,
                estimated_prompt_tokens=prepared.estimated_tokens,
                model=loop_result.model,
                prompt_id=self._prompt.prompt_id,
                prompt_version=self._prompt.version,
                elapsed_seconds=elapsed_seconds,
                prompt_tokens=loop_result.prompt_tokens,
                completion_tokens=loop_result.completion_tokens,
                total_tokens=loop_result.total_tokens,
                response_id=loop_result.response_ids[-1],
                response_ids=loop_result.response_ids,
                tool_calls_count=loop_result.tool_calls_count,
                tool_names=loop_result.tool_names,
                summary_updated=summary_updated,
                has_summary=session.summary is not None,
                requires_confirmation=loop_result.confirmation is not None,
            )

            try:
                self._check_stream_deadline(deadline)
                edit.save()
            except ChatServiceError:
                self._cancel_confirmation(session.pending_confirmation_id)
                self._check_stream_deadline(deadline)
                raise

        yield ChatStreamCompleted(result=result)

    @staticmethod
    def _check_stream_deadline(deadline: float) -> None:
        if monotonic() >= deadline:
            raise ChatStreamTimeoutError()

    def reset_session(self, session_id: str) -> None:
        session_key = self._normalize_session_id(session_id)

        with self._session_client.edit_session(session_key) as edit:
            if edit.session is None:
                return
            self._clear_session(edit.session)
            edit.save()

    def confirm_pending(
        self,
        session_id: str,
    ) -> ToolActionReply:
        session_key = self._normalize_session_id(session_id)
        with self._session_client.edit_session(session_key) as edit:
            session = self._require_session(edit.session)
            confirmation_id = session.pending_confirmation_id
            if confirmation_id is None:
                raise ChatServiceError("В этой сессии нет действия для подтверждения.")

            try:
                execution = self._tool_loop.confirm(confirmation_id)
            except ToolLoopError as error:
                session.pending_confirmation_id = None
                edit.save()
                raise ChatServiceError(f"Не удалось выполнить действие: {error}") from error
            session.pending_confirmation_id = None

            payload = json.loads(execution.content)
            text = "Результат подтвержденного действия:\n" + json.dumps(
                payload,
                ensure_ascii=False,
                indent=2,
            )
            session.messages.extend(
                [
                    {
                        "role": "user",
                        "content": "Подтверждаю ранее подготовленное действие.",
                    },
                    {
                        "role": "assistant",
                        "content": text,
                    },
                ]
            )
            edit.save()
            return ToolActionReply(
                text=text,
                audit=execution.audit,
            )

    def cancel_pending(
        self,
        session_id: str,
    ) -> ToolActionReply:
        session_key = self._normalize_session_id(session_id)
        with self._session_client.edit_session(session_key) as edit:
            session = self._require_session(edit.session)
            confirmation_id = session.pending_confirmation_id
            if confirmation_id is None:
                raise ChatServiceError("В этой сессии нет действия для отмены.")

            try:
                audit = self._tool_loop.cancel(confirmation_id)
            except ToolLoopError as error:
                session.pending_confirmation_id = None
                edit.save()
                raise ChatServiceError(f"Не удалось отменить действие: {error}") from error
            session.pending_confirmation_id = None

            text = "Подготовленное действие отменено."
            session.messages.extend(
                [
                    {
                        "role": "user",
                        "content": "Отменяю ранее подготовленное действие.",
                    },
                    {"role": "assistant", "content": text},
                ]
            )
            edit.save()
            return ToolActionReply(text=text, audit=audit)

    @staticmethod
    def _normalize_session_id(session_id: str) -> str:
        session_key = session_id.strip()
        if not session_key:
            raise ChatServiceError("Session ID не должен быть пустым.")
        return session_key

    def _build_developer_message(self) -> Message:
        return {
            "role": "developer",
            "content": self._chat_instruction,
        }

    @staticmethod
    def _build_user_message(user_text: str) -> Message:
        return {
            "role": "user",
            "content": f"<customer_message>\n{user_text}\n</customer_message>",
        }

    @staticmethod
    def _build_summary_message(
        summary: str | None,
    ) -> Message | None:
        if summary is None:
            return None

        return {
            "role": "user",
            "content": f"<conversation_summary>\n{summary}\n</conversation_summary>",
        }

    @staticmethod
    def _validate_reply(reply: str | None) -> str:
        if reply is None:
            raise ChatServiceError("Модель не вернула текст ответа.")

        cleaned_reply = reply.strip()
        if not cleaned_reply:
            raise ChatServiceError("Модель вернула пустой ответ.")

        return cleaned_reply

    def create_session(self) -> str:
        session_id = uuid4().hex

        self._session_client.save_session(session_id, ChatSession())
        return session_id

    def close(self) -> None:
        self._session_client.close()

    @staticmethod
    def _require_session(session: ChatSession | None) -> ChatSession:
        if session is None:
            raise ChatSessionNotFoundError("Чат-сессия не найдена.")
        return session

    def get_session(self, session_id: str) -> ChatSessionSnapshot:
        session_key = self._normalize_session_id(session_id)
        session = self._require_session(self._session_client.get_session(session_key))
        return self._build_session_snapshot(session_key, session)

    def clear_session(self, session_id: str) -> None:
        session_key = self._normalize_session_id(session_id)
        with self._session_client.edit_session(session_key) as edit:
            self._clear_session(self._require_session(edit.session))
            edit.save()

    def delete_session(self, session_id: str) -> None:
        session_key = self._normalize_session_id(session_id)
        with self._session_client.edit_session(session_key) as edit:
            session = self._require_session(edit.session)
            edit.delete()
            self._cancel_confirmation(session.pending_confirmation_id)

    def _clear_session(self, session: ChatSession) -> None:
        self._cancel_confirmation(session.pending_confirmation_id)
        session.pending_confirmation_id = None
        session.messages.clear()
        session.summary = None

    def _cancel_confirmation(self, confirmation_id: str | None) -> None:
        if confirmation_id is not None:
            with contextlib.suppress(ToolLoopError):
                self._tool_loop.cancel(confirmation_id)

    @classmethod
    def _build_session_snapshot(
        cls,
        session_id: str,
        session: ChatSession,
    ) -> ChatSessionSnapshot:
        messages: list[ChatHistoryMessage] = []

        for message in session.messages:
            role = message["role"]
            content = message.get("content")

            if role not in {"user", "assistant"}:
                continue
            if not isinstance(content, str):
                continue

            messages.append(
                ChatHistoryMessage(
                    role=role,
                    content=cls._to_public_content(
                        role,
                        content,
                    ),
                )
            )

        return ChatSessionSnapshot(
            session_id=session_id,
            messages=tuple(messages),
            history_messages=len(messages),
            has_summary=session.summary is not None,
            pending_confirmation=(session.pending_confirmation_id is not None),
        )

    @staticmethod
    def _to_public_content(
        role: Literal["user", "assistant"],
        content: str,
    ) -> str:
        prefix = "<customer_message>\n"
        suffix = "\n</customer_message>"

        if role == "user" and content.startswith(prefix) and content.endswith(suffix):
            return content[len(prefix) : -len(suffix)]

        return content
