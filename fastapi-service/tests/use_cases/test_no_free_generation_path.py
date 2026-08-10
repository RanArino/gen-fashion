"""MV-8: no free bypass path to image generation.

The audit behind this file: `AgentRunRequest.phase` is what decides whether the
agent tree that runs includes `style_synthesizer`, and therefore whether an
image is generated. There are exactly three places in `app/use_cases/` that
dispatch an agent run, and only one of them passes `phase="generate"`:

    select_source.py:87     phase="propose"    -- proposal only, free by design
    assist_session.py:97    phase="propose"    -- proposal only, free by design
    select_candidates.py:95 phase="generate"   -- gated by the coin debit

The two propose paths are deliberately not charged: they produce candidate
suggestions, not an image, and `req-phase03.md` §3 keeps `style_synthesizer`
out of the propose tree structurally so that "no generation without consent"
does not depend on anyone remembering. They stay bounded by
`enforce_daily_generation_limit`, which all three call.

These tests fail when a fourth dispatch site appears, or when an existing one
starts generating, without a charge beside it -- in the spirit of NE-4's
coverage test. They are deliberately source-level: the point is to catch a
path that no runtime test thought to exercise.
"""

import ast
import inspect
from pathlib import Path

import pytest

from app.adapters.in_memory_wallet_repo import InMemoryWalletRepository
from app.config import Settings
from app.use_cases.styling import select_candidates as select_candidates_module

USE_CASES_DIR = Path(inspect.getfile(select_candidates_module)).parent

# Every dispatch site, as (module filename, phase). Updating this list is the
# deliberate, visible act of accepting a new generation path.
KNOWN_DISPATCH_SITES = {
    ("select_source.py", "propose"),
    ("assist_session.py", "propose"),
    ("select_candidates.py", "generate"),
}

CHARGED_MODULES = {"select_candidates.py"}


def _dispatch_sites():
    """Find every `agent_run.start_session_run(...)` call and its phase."""
    found = set()
    for path in sorted(USE_CASES_DIR.glob("*.py")):
        tree = ast.parse(path.read_text())
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            func = node.func
            if not (isinstance(func, ast.Attribute) and func.attr == "start_session_run"):
                continue
            phase = None
            for argument in node.args:
                if isinstance(argument, ast.Call):
                    for keyword in argument.keywords:
                        if keyword.arg == "phase" and isinstance(keyword.value, ast.Constant):
                            phase = keyword.value.value
            found.add((path.name, phase))
    return found


def test_the_set_of_agent_dispatch_sites_has_not_changed():
    assert _dispatch_sites() == KNOWN_DISPATCH_SITES, (
        "A generation entry point was added, removed, or changed phase. "
        "If it can produce an image, it must route through the coin debit "
        "gate (MV-8); if it is free by design, say so here and in the "
        "module's docstring."
    )


def test_every_generating_path_is_in_a_module_that_charges():
    generating = {name for name, phase in _dispatch_sites() if phase == "generate"}
    assert generating <= CHARGED_MODULES


@pytest.mark.parametrize("module_name", sorted(CHARGED_MODULES))
def test_the_charging_modules_actually_call_the_debit_gate(module_name):
    source = (USE_CASES_DIR / module_name).read_text()
    assert "charge_for_generation(" in source
    assert "refund_generation(" in source


def test_removing_the_charge_would_be_caught():
    """Proves the guard above is not vacuous.

    Running the real use case against a wallet whose signup grant is zero must
    refuse. If someone deleted the `charge_for_generation` call, this passes
    silently -- which is exactly why the source-level assertions above exist
    alongside it, rather than instead of it.
    """
    from uuid import uuid4

    import asyncio

    from app.domain.billing import InsufficientCoinBalance
    from app.domain.styling import (
        ClothingSource,
        StyleSession,
        StyleSessionId,
        StyleSessionState,
        UserPreference,
    )
    from app.use_cases.styling import SelectCandidatesUseCase
    from tests.use_cases.test_styling_use_cases import FakeAgentRun, FakeStylingRepo

    async def scenario():
        repo = FakeStylingRepo()
        session_id = uuid4()
        await repo.create(
            StyleSession(
                id=StyleSessionId(session_id),
                user_id="user-123",
                state=StyleSessionState.PROPOSING,
                clothing_source=ClothingSource.SHARED_CLOSET,
                shared_closet_id="adult-01",
                user_preference=UserPreference(),
                proposed_candidates=[{"item_id": "item-1"}],
            )
        )
        use_case = SelectCandidatesUseCase(
            repo,
            FakeAgentRun(),
            InMemoryWalletRepository(),
            Settings(
                max_daily_generations_per_user=5,
                coin_cost_generation=1,
                signup_grant_coins=0,
            ),
        )
        with pytest.raises(InsufficientCoinBalance):
            await use_case.execute("user-123", str(session_id), ["item-1"])

    asyncio.run(scenario())
