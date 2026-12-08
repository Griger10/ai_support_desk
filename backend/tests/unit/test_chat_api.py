from contextlib import closing
from types import SimpleNamespace
from typing import cast

from fastapi.testclient import TestClient

from ai_support_desk.chat import ChatService, ChatTextDelta, InMemorySessionClient
from ai_support_desk.conversation import ConversationSummaryService
from ai_support_desk.history import SlidingWindowHistory, TokenCounter
from ai_support_desk.tools import BoundedToolLoop

from tests.unit.fakes import FailingAfterDeltaToolLoop, PausedToolLoop, UnusedSummaryService


def test_chat_sessions_are_isolated(
    client: TestClient,
    fake_container: SimpleNamespace,
    chat_service: ChatService,
) -> None:
    fake_container.chat_service = chat_service

    first_id = client.post("/chat/sessions").json()["session_id"]
    second_id = client.post("/chat/sessions").json()["session_id"]

    response = client.post(
        f"/chat/sessions/{first_id}/messages",
        json={"message": "Где мой заказ?"},
    )

    assert response.status_code == 200
    assert response.json()["text"] == "Ваш заказ находится в пути."

    first = client.get(f"/chat/sessions/{first_id}")
    second = client.get(f"/chat/sessions/{second_id}")

    assert first.json()["history_messages"] == 2
    assert second.json()["history_messages"] == 0


def test_clear_and_delete_chat_session(
    client: TestClient,
    fake_container: SimpleNamespace,
    chat_service: ChatService,
) -> None:
    fake_container.chat_service = chat_service
    session_id = client.post("/chat/sessions").json()["session_id"]
    client.post(
        f"/chat/sessions/{session_id}/messages",
        json={"message": "Где мой заказ?"},
    )

    clear_response = client.delete(f"/chat/sessions/{session_id}/messages")
    assert clear_response.status_code == 204
    session = client.get(f"/chat/sessions/{session_id}")
    assert session.json()["history_messages"] == 0

    delete_response = client.delete(f"/chat/sessions/{session_id}")
    assert delete_response.status_code == 204
    assert client.get(f"/chat/sessions/{session_id}").status_code == 404


def test_stream_returns_deltas_and_completed_event(
    client: TestClient,
    fake_container: SimpleNamespace,
    chat_service: ChatService,
) -> None:
    fake_container.chat_service = chat_service
    session_id = client.post("/chat/sessions").json()["session_id"]

    with client.stream(
        "POST",
        f"/chat/sessions/{session_id}/messages/stream",
        json={"message": "Где мой заказ?"},
    ) as response:
        body = "".join(response.iter_text())

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert body.count("event: delta") == 2
    assert "Ваш заказ " in body
    assert "находится в пути." in body
    assert "event: completed" in body
    session = client.get(f"/chat/sessions/{session_id}")
    assert session.json()["history_messages"] == 2


def test_stream_error_does_not_save_history(
    client: TestClient,
    fake_container: SimpleNamespace,
) -> None:
    fake_container.chat_service = ChatService(
        tool_loop=cast(BoundedToolLoop, cast(object, FailingAfterDeltaToolLoop())),
        history_policy=SlidingWindowHistory(
            token_counter=TokenCounter(),
            input_token_budget=6_000,
        ),
        summary_service=cast(ConversationSummaryService, cast(object, UnusedSummaryService())),
        session_client=InMemorySessionClient(),
    )
    session_id = client.post("/chat/sessions").json()["session_id"]

    with client.stream(
        "POST",
        f"/chat/sessions/{session_id}/messages/stream",
        json={"message": "Дайте длинный ответ."},
    ) as response:
        body = "".join(response.iter_text())

    assert response.status_code == 200
    assert "event: delta" in body
    assert "event: error" in body
    assert "chat_stream_failed" in body
    session = client.get(f"/chat/sessions/{session_id}")
    assert session.json()["history_messages"] == 0


def test_active_stream_blocks_session_changes_until_closed(
    client: TestClient,
    fake_container: SimpleNamespace,
    chat_service: ChatService,
) -> None:
    fake_container.chat_service = chat_service
    session_id = client.post("/chat/sessions").json()["session_id"]
    session_url = f"/chat/sessions/{session_id}"

    with closing(chat_service.stream_reply(session_id, "Где мой заказ?")) as stream:
        assert isinstance(next(stream), ChatTextDelta)
        assert client.delete(f"{session_url}/messages").status_code == 409
        assert client.delete(session_url).status_code == 409

    assert client.get(session_url).json()["history_messages"] == 0
    assert client.delete(session_url).status_code == 204


def test_stream_deadline_releases_session_while_tool_loop_is_blocked(
    client: TestClient,
    fake_container: SimpleNamespace,
) -> None:
    tool_loop = PausedToolLoop()
    fake_container.chat_service = ChatService(
        tool_loop=cast(BoundedToolLoop, cast(object, tool_loop)),
        history_policy=SlidingWindowHistory(
            token_counter=TokenCounter(),
            input_token_budget=6_000,
        ),
        summary_service=cast(ConversationSummaryService, cast(object, UnusedSummaryService())),
        session_client=InMemorySessionClient(),
        stream_timeout_seconds=0.25,
    )
    session_id = client.post("/chat/sessions").json()["session_id"]
    session_url = f"/chat/sessions/{session_id}"

    try:
        with client.stream(
            "POST",
            f"{session_url}/messages/stream",
            json={"message": "Test message"},
        ) as response:
            body = "".join(response.iter_text())

        assert tool_loop.started.is_set()
        assert "chat_stream_timeout" in body
        assert "event: completed" not in body
        assert client.get(session_url).json()["history_messages"] == 0
        assert client.delete(session_url).status_code == 204
    finally:
        tool_loop.resume.set()
