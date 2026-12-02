from typing import Any
from uuid import uuid4

from fastapi import Request, Response


async def add_request_id(
    request: Request,
    call_next: Any,
) -> Response:
    request_id = uuid4().hex
    request.state.request_id = request_id

    response: Response = await call_next(request)
    response.headers["X-Request-ID"] = request_id
    return response
