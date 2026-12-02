class ChatServiceError(RuntimeError):
    pass


class ChatSessionNotFoundError(ChatServiceError):
    pass
