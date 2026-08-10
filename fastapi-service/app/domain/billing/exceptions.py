class BillingException(Exception):
    """Base exception for the billing domain."""
    pass


class InsufficientCoinBalance(BillingException):
    """Raised when a debit would take the balance below zero.

    Mapped to HTTP 402 by the routes, deliberately distinct from
    DailyGenerationLimitExceeded's 429 (req-phase03.md §5.1): buying coins
    resolves this refusal, and does nothing for the daily cap.
    """
    pass
