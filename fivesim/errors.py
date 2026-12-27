"""Exception types for the fivesim library."""


class FiveSimError(Exception):
    """Base error for this library."""


class TurnstileError(FiveSimError):
    """cfsolve could not produce a Cloudflare Turnstile token."""


class RateLimitError(FiveSimError):
    """5sim returned HTTP 429 (rate limit)."""

    def __init__(self, message, status=429, retry_after=None, body=None):
        super().__init__(message)
        self.status = status
        self.retry_after = retry_after
        self.body = body


class LoginError(FiveSimError):
    """5sim rejected the login request."""

    def __init__(self, message, status=None, code=None, body=None,
                 invalid_credentials=False, rate_limited=False,
                 turnstile_failed=False):
        super().__init__(message)
        self.status = status
        self.code = code
        self.body = body
        self.invalid_credentials = invalid_credentials
        self.rate_limited = rate_limited
        self.turnstile_failed = turnstile_failed


class ProfileError(FiveSimError):
    """Could not read /v1/user/profile."""

    def __init__(self, message, status=None, body=None):
        super().__init__(message)
        self.status = status
        self.body = body


class BuyError(FiveSimError):
    """A purchase or order action was rejected by 5sim."""

    def __init__(self, message, status=None, code=None, body=None):
        super().__init__(message)
        self.status = status
        self.code = code
        self.body = body
