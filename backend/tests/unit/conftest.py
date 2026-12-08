from collections.abc import Iterator
from decimal import Decimal
from types import SimpleNamespace
from typing import cast

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from ai_support_desk.api.di import get_container
from ai_support_desk.api.entrypoint import create_api
from ai_support_desk.chat import ChatService, InMemorySessionClient
from ai_support_desk.conversation import ConversationSummaryService
from ai_support_desk.history import SlidingWindowHistory, TokenCounter
from ai_support_desk.llm.cost import LLMCostEstimator
from ai_support_desk.tools import BoundedToolLoop
from tests.unit.fakes import FakeToolLoop, UnusedSummaryService


@pytest.fixture
def fake_container() -> SimpleNamespace:
    return SimpleNamespace(
        cost_estimator=LLMCostEstimator(
            input_price_per_million=Decimal("2"),
            output_price_per_million=Decimal("8"),
            currency="RUB",
        )
    )


@pytest.fixture
def application() -> Iterator[FastAPI]:
    app = create_api()
    yield app
    app.dependency_overrides.clear()


@pytest.fixture
def client(
    application: FastAPI,
    fake_container: SimpleNamespace,
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[TestClient]:
    monkeypatch.setenv("LLM_API_KEY", "test-key")
    monkeypatch.setenv("REDIS_HOST", "localhost")
    monkeypatch.setenv("REDIS_PORT", "6379")
    monkeypatch.setenv("REDIS_DB", "0")
    application.dependency_overrides[get_container] = lambda: fake_container

    with TestClient(application) as test_client:
        yield test_client


@pytest.fixture
def chat_service() -> ChatService:
    return ChatService(
        tool_loop=cast(BoundedToolLoop, cast(object, FakeToolLoop())),
        history_policy=SlidingWindowHistory(
            token_counter=TokenCounter(),
            input_token_budget=6_000,
        ),
        summary_service=cast(ConversationSummaryService, cast(object, UnusedSummaryService())),
        session_client=InMemorySessionClient(),
    )
