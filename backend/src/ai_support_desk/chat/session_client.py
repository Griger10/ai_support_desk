import logging
from abc import abstractmethod
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager, suppress
from dataclasses import dataclass
from functools import partial
from threading import Event, Lock, Thread
from time import monotonic
from typing import Protocol
from uuid import uuid4

from redis import Redis
from redis.exceptions import LockError, LockNotOwnedError, RedisError
from redis.lock import Lock as RedisLock

from ai_support_desk.chat.dto import ChatSession
from ai_support_desk.chat.errors import (
    ChatSessionConflictError,
    ChatSessionNotFoundError,
    ChatStreamTimeoutError,
)

logger = logging.getLogger(__name__)

_SESSION_BUSY = "Чат-сессия уже обрабатывается."
_LOCK_LOST = "Блокировка чат-сессии потеряна."
_LOCK_TTL_SECONDS = 30

_SAVE_SESSION = """
if redis.call('GET', KEYS[1]) ~= ARGV[1] then
    return 0
end
return redis.call('SET', KEYS[2], ARGV[2], 'XX') and 1 or 0
"""

_DELETE_SESSION = """
if redis.call('GET', KEYS[1]) ~= ARGV[1] then
    return 0
end
return redis.call('DEL', KEYS[2])
"""


@dataclass(slots=True)
class SessionEdit:
    session: ChatSession | None
    _save: Callable[[ChatSession], None]
    _delete: Callable[[], None]

    def save(self) -> None:
        if self.session is None:
            raise ChatSessionNotFoundError("Чат-сессия не найдена.")
        self._save(self.session)

    def delete(self) -> None:
        self._delete()


class SessionClient(Protocol):
    @abstractmethod
    def save_session(self, uuid: str, session: ChatSession) -> None: ...

    @abstractmethod
    def get_session(self, uuid: str) -> ChatSession | None: ...

    @abstractmethod
    def edit_session(
        self, uuid: str, *, deadline: float | None = None
    ) -> AbstractContextManager[SessionEdit]: ...

    @abstractmethod
    def close(self) -> None: ...


class InMemorySessionClient(SessionClient):
    def __init__(self) -> None:
        self._sessions: dict[str, str] = {}
        self._editing: dict[str, tuple[object, float | None]] = {}
        self._lock = Lock()

    def save_session(self, uuid: str, session: ChatSession) -> None:
        data = session.to_json()
        with self._lock:
            self._sessions[uuid] = data

    def get_session(self, uuid: str) -> ChatSession | None:
        with self._lock:
            data = self._sessions.get(uuid)
        return ChatSession.from_json(data) if data is not None else None

    @contextmanager
    def edit_session(self, uuid: str, *, deadline: float | None = None) -> Iterator[SessionEdit]:
        owner = self._begin_edit(uuid, deadline)
        try:
            yield SessionEdit(
                self.get_session(uuid),
                partial(self._save_edit, uuid, owner),
                partial(self._delete_edit, uuid, owner),
            )
        finally:
            with self._lock:
                if self._editing.get(uuid) == (owner, deadline):
                    del self._editing[uuid]

    def _begin_edit(self, uuid: str, deadline: float | None) -> object:
        owner = object()
        with self._lock:
            now = monotonic()
            if deadline is not None and now >= deadline:
                raise ChatStreamTimeoutError()
            current = self._editing.get(uuid)
            if current is not None:
                _, expires_at = current
                if expires_at is None or now < expires_at:
                    raise ChatSessionConflictError(_SESSION_BUSY)
            self._editing[uuid] = (owner, deadline)
        return owner

    def _save_edit(self, uuid: str, owner: object, session: ChatSession) -> None:
        data = session.to_json()
        with self._lock:
            self._require_edit_owner(uuid, owner)
            self._sessions[uuid] = data

    def _delete_edit(self, uuid: str, owner: object) -> None:
        with self._lock:
            self._require_edit_owner(uuid, owner)
            del self._sessions[uuid]

    def _require_edit_owner(self, uuid: str, owner: object) -> None:
        edit = self._editing.get(uuid)
        if edit is None or edit[0] is not owner or uuid not in self._sessions:
            raise ChatSessionConflictError(_LOCK_LOST)
        _, deadline = edit
        if deadline is not None and monotonic() >= deadline:
            raise ChatStreamTimeoutError()

    def close(self) -> None:
        with self._lock:
            self._sessions.clear()


class RedisSessionClient(SessionClient):
    def __init__(self, host: str, port: int, db: int) -> None:
        self._client = Redis(host=host, port=port, db=db, decode_responses=True)
        self._save_locked_session = self._client.register_script(_SAVE_SESSION)
        self._delete_locked_session = self._client.register_script(_DELETE_SESSION)

    def save_session(self, uuid: str, session: ChatSession) -> None:
        self._client.set(uuid, session.to_json())

    def get_session(self, uuid: str) -> ChatSession | None:
        data = self._client.get(uuid)
        return ChatSession.from_json(data) if data is not None else None

    @contextmanager
    def edit_session(self, uuid: str, *, deadline: float | None = None) -> Iterator[SessionEdit]:
        lock_key = f"chat:session:lock:{{{uuid}}}"
        token = uuid4().hex
        timeout = self._lock_timeout(deadline)
        if timeout < 0.001:
            raise ChatStreamTimeoutError()
        lock = self._client.lock(lock_key, timeout=timeout, thread_local=False)
        if not lock.acquire(blocking=False, token=token):
            raise ChatSessionConflictError(_SESSION_BUSY)

        stop = Event()

        try:
            Thread(target=self._renew_lock, args=(lock, stop, deadline), daemon=True).start()
            yield SessionEdit(
                self.get_session(uuid),
                partial(self._save_edit, uuid, lock_key, token),
                partial(self._delete_edit, uuid, lock_key, token),
            )
        finally:
            stop.set()
            try:
                with suppress(LockNotOwnedError):
                    lock.release()
            except RedisError:
                logger.warning("Could not release chat session lock", exc_info=True)

    def _save_edit(self, uuid: str, lock_key: str, token: str, session: ChatSession) -> None:
        saved = self._save_locked_session(keys=[lock_key, uuid], args=[token, session.to_json()])
        if saved != 1:
            raise ChatSessionConflictError(_LOCK_LOST)

    def _delete_edit(self, uuid: str, lock_key: str, token: str) -> None:
        deleted = self._delete_locked_session(keys=[lock_key, uuid], args=[token])
        if deleted != 1:
            raise ChatSessionConflictError(_LOCK_LOST)

    @staticmethod
    def _lock_timeout(deadline: float | None) -> float:
        if deadline is None:
            return _LOCK_TTL_SECONDS
        return min(_LOCK_TTL_SECONDS, deadline - monotonic())

    def _renew_lock(self, lock: RedisLock, stop: Event, deadline: float | None) -> None:
        while not stop.wait(_LOCK_TTL_SECONDS / 3):
            timeout = self._lock_timeout(deadline)
            if timeout < 0.001:
                return
            try:
                lock.extend(timeout, replace_ttl=True)
            except LockError:
                return
            except RedisError:
                logger.warning("Could not renew chat session lock", exc_info=True)

    def close(self) -> None:
        self._client.close()
