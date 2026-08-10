from abc import ABC, abstractmethod

from app.domain.billing import CoinTransaction, TransactionReason


class WalletRepositoryPort(ABC):
    """Persistence for the coin ledger (MV-1, MV-2, ADL-041).

    Every method is idempotent on `ref_id`: replaying a call with a `ref_id`
    that has already been recorded returns the original transaction and moves
    the balance a second time under no circumstances. Implementations must
    provide that guarantee against concurrent callers, not merely against
    sequential retries -- the debit gate keys on `session_id`, and two
    in-flight requests for one session is the ordinary case, not the exotic
    one.

    MW writes purchased grants through `credit`, which is why this is a port
    rather than a concrete class.
    """

    @abstractmethod
    async def credit(
        self, user_id: str, ref_id: str, amount: int, reason: TransactionReason
    ) -> CoinTransaction:
        """Add coins. Replaying `ref_id` returns the original transaction."""
        raise NotImplementedError

    @abstractmethod
    async def debit(
        self, user_id: str, ref_id: str, amount: int, reason: TransactionReason
    ) -> CoinTransaction:
        """Spend coins.

        Raises `InsufficientCoinBalance` if the balance would go below zero.
        Replaying `ref_id` returns the original transaction without charging
        again, and does so even when the current balance could no longer
        afford the charge.
        """
        raise NotImplementedError

    @abstractmethod
    async def balance(self, user_id: str) -> int:
        """Current balance. Zero for a user with no wallet."""
        raise NotImplementedError

    @abstractmethod
    async def ensure_signup_grant(self, user_id: str, amount: int) -> None:
        """Issue the one-time signup grant if it has not been issued (ADL-048).

        Keyed `signup:{user_id}`, so calling this on every wallet operation is
        safe and is how the grant reaches accounts that existed before this
        milestone shipped -- there is no server-side signup event to hang it
        on.
        """
        raise NotImplementedError

    @abstractmethod
    async def transactions(self, user_id: str) -> list[CoinTransaction]:
        """Every ledger row for the user, oldest first.

        Exists so that the ledger can be re-summed independently of the cached
        balance (MV-7), and is what NE-5's anonymization will read.
        """
        raise NotImplementedError
