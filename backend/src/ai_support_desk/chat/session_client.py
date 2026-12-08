from abc import abstractmethod
from threading import Lock
from typing import Protocol

from redis import Redis

from ai_support_desk.chat import ChatSession


class SessionClient(Protocol):
    @abstractmethod
    def save_session(self, uuid: str, session: ChatSession) -> None: ...
    @abstractmethod
    def delete_session(self, uuid: str) -> ChatSession | None: ...
    @abstractmethod
    def get_session(self, uuid: str) -> ChatSession | None: ...
    @abstractmethod
    def close(self) -> None: ...
    @abstractmethod
    def save_changes(self) -> None: ...


class InMemorySessionClient(SessionClient):
    def __init__(self) -> None:
        self._sessions: dict[str, ChatSession] = {}
        self._lock = Lock()

    def save_session(self, uuid: str, session: ChatSession) -> None:
        with self._lock:
            self._sessions[uuid] = session

    def delete_session(self, uuid: str) -> ChatSession | None:
        with self._lock:
            return self._sessions.pop(uuid, None)

    def get_session(self, uuid: str) -> ChatSession | None:
        with self._lock:
            return self._sessions.get(uuid)

    def close(self) -> None:
        self._sessions.clear()

    def save_changes(self) -> None:
        return None


class RedisSessionClient(SessionClient):
    def __init__(self, host: str, port: int, db: int) -> None:
        self._client = Redis(host=host, port=port, db=db)

    @property
    def client(self) -> Redis:
        return self._client

    def save_session(self, uuid: str, session: ChatSession) -> None:
        self.client.set(uuid, session.to_json())

    def delete_session(self, uuid: str) -> ChatSession | None:
        session = self.get_session(uuid)
        if session is not None:
            self.client.delete(uuid)
            return session
        return None

    def get_session(self, uuid: str) -> ChatSession | None:
        data = self.client.get(uuid)
        if data is None:
            return None
        return ChatSession.from_json(str(data))

    def close(self) -> None:
        self.client.close()

    def save_changes(self) -> None:
        self.client.save()
