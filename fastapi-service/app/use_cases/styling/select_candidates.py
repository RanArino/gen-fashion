from dataclasses import dataclass
from uuid import UUID

from app.config import Settings, get_settings
from app.domain.styling import StyleSessionId, StyleSessionNotFound, StyleSessionState
from app.ports import (
    AgentRunPort,
    AgentRunRequest,
    StylingRepositoryPort,
    WalletRepositoryPort,
)
from app.use_cases.billing.charge_for_generation import (
    charge_for_generation,
    refund_generation,
)
from app.use_cases.styling.daily_generation_limit import enforce_daily_generation_limit
from app.use_cases.styling.select_source import AgentRunStartFailed


@dataclass(frozen=True)
class SelectCandidatesResult:
    session_id: str
    status: str
    source: str


class SelectCandidatesUseCase:
    """Persist explicit candidate consent and trigger generation."""

    def __init__(
        self,
        styling_repo: StylingRepositoryPort,
        agent_run: AgentRunPort,
        wallet_repo: WalletRepositoryPort,
        settings: Settings | None = None,
    ):
        self.styling_repo = styling_repo
        self.agent_run = agent_run
        self.wallet_repo = wallet_repo
        self._settings = settings or get_settings()

    async def execute(
        self, user_id: str, session_id: str, selected_item_ids: list[str]
    ) -> SelectCandidatesResult:
        session = await self.styling_repo.get_by_id(
            user_id, StyleSessionId(UUID(session_id))
        )
        if session is None:
            raise StyleSessionNotFound(f"Style session not found: {session_id}")
        if session.state != StyleSessionState.PROPOSING:
            if session.state == StyleSessionState.ERROR:
                raise ValueError(
                    "This session failed before generation could start. "
                    "Please start a new session."
                )
            raise ValueError(
                "Candidate selection is only available after candidates are proposed."
            )
        if not selected_item_ids:
            raise ValueError("At least one candidate must be selected")

        by_id = {
            str(item.get("item_id") or item.get("itemId")): item
            for item in session.proposed_candidates
        }
        unknown = [item_id for item_id in selected_item_ids if item_id not in by_id]
        if unknown:
            raise ValueError(f"Unknown candidate ids: {', '.join(unknown)}")
        selected = [by_id[item_id] for item_id in selected_item_ids]
        await enforce_daily_generation_limit(self.styling_repo, self._settings, user_id)
        # The debit commits here (ADL-041, revised): after every check that can
        # refuse the request, and before the expensive work is dispatched.
        # ref_id = session_id, so a replayed request charges once.
        await charge_for_generation(
            self.wallet_repo, self._settings, user_id, session_id
        )
        session.select_candidates(selected)
        await self.styling_repo.update(session)
        preference = session.user_preference
        try:
            await self.agent_run.start_session_run(
                AgentRunRequest(
                    session_id=session_id,
                    user_id=user_id,
                    source=session.clothing_source.value,
                    shared_closet_id=session.shared_closet_id,
                    user_preference={
                        "occasion": preference.occasion if preference else None,
                        "season": preference.season if preference else None,
                        "style": preference.style if preference else None,
                        "colorPreference": preference.color_preference if preference else None,
                        "gender": preference.gender if preference else None,
                        "language": preference.language if preference else None,
                    },
                    phase="generate",
                    selected_items=selected,
                )
            )
        except Exception as exc:
            session.mark_error()
            await self.styling_repo.update(session)
            # The one window ADL-041 accepts: charged for a run that never
            # started. This is the single place it can happen, so it is the
            # single place it is compensated.
            await refund_generation(
                self.wallet_repo, self._settings, user_id, f"{session_id}:refund"
            )
            raise AgentRunStartFailed("Failed to start coordinate generation") from exc
        return SelectCandidatesResult(
            session_id=session_id,
            status=session.state.value,
            source=session.clothing_source.value,
        )
