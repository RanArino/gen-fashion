from dataclasses import dataclass

from app.config import Settings, get_settings
from app.ports import WalletRepositoryPort


@dataclass(frozen=True)
class WalletBalanceResult:
    balance: int


class GetWalletBalanceUseCase:
    """Read the user's coin balance, issuing the signup grant if it is due.

    Reading a balance is the other place a new account can first be seen, so
    the grant is ensured here too (ADL-048). Without that, a brand-new user
    would be shown 0 coins and only discover they had four by attempting a
    generation -- the balance display would be telling them something false.
    """

    def __init__(
        self,
        wallet_repo: WalletRepositoryPort,
        settings: Settings | None = None,
    ):
        self.wallet_repo = wallet_repo
        self._settings = settings or get_settings()

    async def execute(self, user_id: str) -> WalletBalanceResult:
        await self.wallet_repo.ensure_signup_grant(
            user_id, self._settings.signup_grant_coins
        )
        return WalletBalanceResult(balance=await self.wallet_repo.balance(user_id))
