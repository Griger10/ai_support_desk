class ChatServiceError(RuntimeError):
    pass


class ChatSessionNotFoundError(ChatServiceError):
    pass


class ChatSessionConflictError(ChatServiceError):
    pass


class ChatStreamTimeoutError(ChatServiceError):
    def __init__(self) -> None:
        super().__init__("Истекло время ожидания ответа чата.")
