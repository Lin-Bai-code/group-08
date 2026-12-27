"""Business failures shared by CLI callers and HTTP handlers."""


class BusinessError(ValueError):
    def __init__(self, message, code="INVALID_ARGUMENT", status=400):
        super().__init__(message)
        self.code = code
        self.status = status


def not_found(message):
    return BusinessError(message, "NOT_FOUND", 404)


def forbidden(message):
    return BusinessError(message, "FORBIDDEN", 403)


def conflict(message):
    return BusinessError(message, "CONFLICT", 409)
