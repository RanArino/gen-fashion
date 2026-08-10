import logging

from app.config import Settings
from app.domain.billing import TransactionReason
from app.ports import WalletRepositoryPort

logger = logging.getLogger(__name__)


async def charge_for_generation(
    wallet_repo: WalletRepositoryPort,
    settings: Settings,
    user_id: str,
    ref_id: str,
) -> None:
    """Debit one generation's worth of coins (MV-4).

    Shaped like `enforce_daily_generation_limit`: a module-level function that
    either returns or raises, so the caller reads as a list of gates rather
    than as a sequence of objects to assemble.

    Raises `InsufficientCoinBalance`, which the routes map to HTTP 402 --
    deliberately distinct from the daily cap's 429, because buying coins
    resolves one refusal and does nothing for the other (req §5.1).

    The signup grant is ensured first. There is no server-side signup event in
    this codebase to hang it on, so first use is when a new account's coins
    appear; the grant's `signup:{user_id}` key makes doing this on every charge
    a no-op after the first (ADL-048).
    """
    await wallet_repo.ensure_signup_grant(user_id, settings.signup_grant_coins)
    if settings.coin_cost_generation <= 0:
        return
    await wallet_repo.debit(
        user_id,
        ref_id,
        settings.coin_cost_generation,
        TransactionReason.GENERATION,
    )


async def refund_generation(
    wallet_repo: WalletRepositoryPort,
    settings: Settings,
    user_id: str,
    ref_id: str,
) -> None:
    """Write the compensating credit for a generation that never started.

    ADL-041 accepts that a debit commits slightly before the expensive work
    begins, on the basis that the one window this opens -- a dispatch failure --
    has exactly one place to compensate in. This is that compensation.

    A failure to refund must never replace the dispatch error the caller is
    already raising: that error is what tells the user their session failed,
    and swapping it for a billing error would report the wrong problem. So this
    logs and returns instead of raising. The resulting imbalance stays findable
    in the ledger as a `{session_id}` debit with no `{session_id}:refund`
    beside it.
    """
    if settings.coin_cost_generation <= 0:
        return
    try:
        await wallet_repo.credit(
            user_id,
            ref_id,
            settings.coin_cost_generation,
            TransactionReason.REFUND,
        )
    except Exception:
        logger.exception(
            "Failed to write compensating credit for user=%s ref_id=%s. "
            "The user is charged for a generation that never started.",
            user_id,
            ref_id,
        )
