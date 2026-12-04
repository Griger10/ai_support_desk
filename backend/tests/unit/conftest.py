from collections.abc import Iterator
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from ai_support_desk.api.di import get_container
from ai_support_desk.api.entrypoint import create_api


@pytest.fixture
def fake_container() -> SimpleNamespace:
    return SimpleNamespace()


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
    application.dependency_overrides[get_container] = lambda: fake_container

    with TestClient(application) as test_client:
        yield test_client
