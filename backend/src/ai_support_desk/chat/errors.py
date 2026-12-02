class ChatServiceError(RuntimeError):
    pass


class ChatSessionNotFoundError(ChatServiceError):
    pass


class ChatSessionConflictError(ChatServiceError):
    pass
