from fastapi import APIRouter, Depends

from app.auth import verify_firebase_token
from app.dependencies import get_wallet_balance_use_case
from app.use_cases.billing.get_wallet_balance import GetWalletBalanceUseCase

router = APIRouter()


@router.get("")
async def get_wallet(
    user_id: str = Depends(verify_firebase_token),
    use_case: GetWalletBalanceUseCase = Depends(get_wallet_balance_use_case),
):
    """The authenticated user's coin balance (MV-7).

    A brand-new account sees the signup grant here rather than 0, because the
    use case issues it on read.
    """
    result = await use_case.execute(user_id)
    return {"balance": result.balance}
