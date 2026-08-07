from typing import Optional

class APIError(Exception):
    def __init__(
        self,
        status_code: int,
        error_code: str,
        message: str,
        retryable: bool = False,
        correlation_id: Optional[str] = None
    ):
        self.status_code = status_code
        self.error_code = error_code
        self.message = message
        self.retryable = retryable
        self.correlation_id = correlation_id
        super().__init__(self.message)
