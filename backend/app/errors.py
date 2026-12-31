class DomainError(Exception):
    """An error with a message meant for the user."""

    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class NotConnected(DomainError):
    def __init__(self, message: str = "Not connected to Strava"):
        super().__init__(message, 401)


class Forbidden(DomainError):
    """Strava doesn't let us see this."""
