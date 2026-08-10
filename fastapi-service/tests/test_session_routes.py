from datetime import datetime
from uuid import uuid4

from fastapi.testclient import TestClient

from app.auth import verify_firebase_token
from app.config import get_settings
from app.dependencies import (
    get_assist_session_use_case,
    get_create_session_use_case,
    get_image_storage,
    get_select_candidates_use_case,
    get_select_source_use_case,
    get_styling_repository,
)
from app.domain.styling import (
    ClothingSource,
    StyleResult,
    StyleSession,
    StyleSessionId,
    StyleSessionNotFound,
    StyleSessionState,
)
from app.domain.billing import InsufficientCoinBalance
from app.domain.styling.exceptions import DailyGenerationLimitExceeded
from app.main import app


def reset_overrides():
    app.dependency_overrides = {}


class CreateUseCase:
    async def execute(self, user_id):
        return type(
            "Result",
            (),
            {"session_id": "session-1", "status": "SOURCE_SELECTING", "source": "UNSET"},
        )()


class SelectUseCase:
    def __init__(self, error=None):
        self.error = error

    async def execute(self, **kwargs):
        if self.error:
            raise self.error
        return type(
            "Result",
            (),
            {"session_id": kwargs["session_id"], "status": "SEARCHING", "source": kwargs["source"].value},
        )()


class FailingSelectUseCase:
    async def execute(self, **kwargs):
        from app.use_cases.styling import AgentRunStartFailed

        raise AgentRunStartFailed("Failed to start styling run")


class SelectCandidatesRouteUseCase:
    async def execute(self, user_id, session_id, selected_item_ids):
        assert selected_item_ids == ["item-1"]
        return type(
            "Result",
            (),
            {"session_id": session_id, "status": "PROPOSING", "source": "SHARED_CLOSET"},
        )()


class DailyLimitSelectCandidatesRouteUseCase:
    async def execute(self, user_id, session_id, selected_item_ids):
        raise DailyGenerationLimitExceeded(
            "Daily generation limit of 5 reached. Limit resets at midnight UTC."
        )


class NoCoinsSelectCandidatesRouteUseCase:
    async def execute(self, user_id, session_id, selected_item_ids):
        raise InsufficientCoinBalance(
            "Insufficient coin balance: 0 available, 1 required."
        )


class NoCoinsAssistRouteUseCase:
    async def execute(self, **kwargs):
        raise InsufficientCoinBalance(
            "Insufficient coin balance: 0 available, 1 required."
        )


class DailyLimitSelectSourceRouteUseCase:
    async def execute(self, **kwargs):
        raise DailyGenerationLimitExceeded(
            "Daily generation limit of 5 reached. Limit resets at midnight UTC."
        )


class AssistRouteUseCase:
    def __init__(self, error=None):
        self.error = error
        self.calls = []

    async def execute(self, *, user_id, session_id, anchor_item_ids, preference):
        self.calls.append((user_id, session_id, anchor_item_ids, preference))
        if self.error:
            raise self.error
        return type(
            "Result",
            (),
            {"session_id": session_id, "status": "SEARCHING", "source": "CLOSET"},
        )()


class StreamRepo:
    def __init__(self, session=None):
        self.session = session

    async def get_by_id(self, user_id, session_id):
        return self.session

    async def list_events(self, user_id, session_id, after_seq=0):
        if after_seq >= 1:
            return []
        return [{"seq": 1, "agentName": "ClosetAgent", "eventKind": "tool_call"}]


class TerminalRaceRepo:
    def __init__(self):
        self.calls = 0

    async def get_by_id(self, user_id, session_id):
        return StreamSession()

    async def list_events(self, user_id, session_id, after_seq=0):
        self.calls += 1
        if self.calls == 1:
            return []
        return [
            {
                "seq": 2,
                "agentName": "StylingAgent",
                "eventKind": "tool_result",
                "toolName": "style_synthesizer",
                "toolResult": {"coordinateImageUrl": "http://image"},
            }
        ]


class StreamSession:
    state = type("State", (), {"value": "COMPLETED"})()
    clothing_source = type("Source", (), {"value": "SHARED_CLOSET"})()


class ProposedSession:
    state = type("State", (), {"value": "PROPOSING"})()
    clothing_source = type("Source", (), {"value": "SHARED_CLOSET"})()
    selected_items = []
    proposed_candidates = [{"item_id": "item-1"}]


class HistoryRepo:
    def __init__(self, sessions):
        self.sessions = sessions
        self.request = None
        self.deleted = []

    async def get_by_id(self, user_id, session_id):
        self.request = (user_id, session_id)
        for session in self.sessions:
            if session.id == session_id and session.user_id == user_id:
                return session
        return None

    async def list_completed(self, user_id, limit=20):
        self.request = (user_id, limit)
        return self.sessions

    async def delete(self, user_id, session_id):
        self.deleted.append((user_id, session_id))
        self.sessions = [
            session
            for session in self.sessions
            if not (session.id == session_id and session.user_id == user_id)
        ]


class FakeImageStorage:
    def __init__(self):
        self.deleted = []

    async def get_download_url(self, image_path):
        return f"https://fresh.example.test/{image_path}?sig=new"

    async def delete_image(self, image_path):
        self.deleted.append(image_path)


def _completed_session(image_url: str, session_id: StyleSessionId | None = None) -> StyleSession:
    completed_at = datetime(2026, 6, 24, 10, 32)
    return StyleSession(
        id=session_id or StyleSessionId(uuid4()),
        user_id="user-123",
        state=StyleSessionState.COMPLETED,
        clothing_source=ClothingSource.SHARED_CLOSET,
        shared_closet_id="adult-01",
        selected_items=[
            {
                "item_id": "item-1",
                "image_url": "https://example.test/item.jpg",
                "category": "top",
                "gender": "common",
                "source": "CLOSET",
            }
        ],
        final_result=StyleResult(coordinate_image_url=image_url),
        created_at=datetime(2026, 6, 24, 10, 30),
        completed_at=completed_at,
    )


def test_create_session_requires_auth():
    reset_overrides()
    client = TestClient(app)

    response = client.post("/sessions")

    assert response.status_code == 401


def test_create_session_returns_source_selecting():
    reset_overrides()
    app.dependency_overrides[verify_firebase_token] = lambda: "user-123"
    app.dependency_overrides[get_create_session_use_case] = lambda: CreateUseCase()
    client = TestClient(app)

    response = client.post("/sessions")

    assert response.status_code == 200
    assert response.json() == {
        "session_id": "session-1",
        "status": "SOURCE_SELECTING",
        "source": "UNSET",
    }
    reset_overrides()


def test_list_sessions_returns_200_with_completed_sessions():
    reset_overrides()
    repo = HistoryRepo(
        [
            _completed_session("https://example.test/first.jpg"),
            _completed_session("https://example.test/second.jpg"),
        ]
    )
    app.dependency_overrides[verify_firebase_token] = lambda: "user-123"
    app.dependency_overrides[get_styling_repository] = lambda: repo

    response = TestClient(app).get("/sessions?limit=2")

    assert response.status_code == 200
    assert repo.request == ("user-123", 2)
    assert [item["style_result"]["coordinate_image_url"] for item in response.json()] == [
        "https://example.test/first.jpg",
        "https://example.test/second.jpg",
    ]
    assert response.json()[0]["selected_items"][0]["item_id"] == "item-1"
    assert response.json()[0]["selected_items"][0]["source"] == "CLOSET"
    reset_overrides()


def test_list_sessions_refreshes_expired_storage_urls(monkeypatch):
    reset_overrides()
    monkeypatch.setenv("R2_ENDPOINT_URL", "http://minio:9000")
    monkeypatch.setenv("R2_PUBLIC_ENDPOINT_URL", "http://localhost:9000")
    monkeypatch.setenv("R2_BUCKET_NAME", "gen-fashion-images")
    get_settings.cache_clear()
    repo = HistoryRepo(
        [
            _completed_session(
                "http://localhost:9000/gen-fashion-images/user-123/"
                "coordinates/result.jpg?X-Amz-Signature=old"
            ),
        ]
    )
    repo.sessions[0].selected_items[0]["image_url"] = (
        "http://localhost:9000/gen-fashion-images/__shared__/"
        "closet/item-1.jpg?X-Amz-Signature=old"
    )
    app.dependency_overrides[verify_firebase_token] = lambda: "user-123"
    app.dependency_overrides[get_styling_repository] = lambda: repo
    app.dependency_overrides[get_image_storage] = lambda: FakeImageStorage()

    response = TestClient(app).get("/sessions?limit=1")

    assert response.status_code == 200
    body = response.json()[0]
    assert (
        body["style_result"]["coordinate_image_url"]
        == "https://fresh.example.test/user-123/coordinates/result.jpg?sig=new"
    )
    assert (
        body["selected_items"][0]["image_url"]
        == "https://fresh.example.test/__shared__/closet/item-1.jpg?sig=new"
    )
    reset_overrides()
    get_settings.cache_clear()


def test_list_sessions_empty_when_no_completed():
    reset_overrides()
    app.dependency_overrides[verify_firebase_token] = lambda: "user-123"
    app.dependency_overrides[get_styling_repository] = lambda: HistoryRepo([])

    response = TestClient(app).get("/sessions")

    assert response.status_code == 200
    assert response.json() == []
    reset_overrides()


def test_get_session_returns_current_session_state():
    reset_overrides()
    session_id = StyleSessionId(uuid4())
    session = _completed_session("https://example.test/result.jpg", session_id)
    session.proposed_candidates = [{"item_id": "candidate-1"}]
    repo = HistoryRepo([session])
    app.dependency_overrides[verify_firebase_token] = lambda: "user-123"
    app.dependency_overrides[get_styling_repository] = lambda: repo

    response = TestClient(app).get(f"/sessions/{session_id}")

    assert response.status_code == 200
    assert response.json()["session_id"] == str(session_id)
    assert response.json()["proposed_candidates"] == [{"item_id": "candidate-1"}]
    assert (
        response.json()["style_result"]["coordinate_image_url"]
        == "https://example.test/result.jpg"
    )
    reset_overrides()


def test_get_session_returns_404_for_missing_or_unowned_session():
    reset_overrides()
    app.dependency_overrides[verify_firebase_token] = lambda: "user-123"
    app.dependency_overrides[get_styling_repository] = lambda: HistoryRepo([])

    response = TestClient(app).get(f"/sessions/{uuid4()}")

    assert response.status_code == 404
    reset_overrides()


def test_delete_session_removes_owned_session_and_coordinate_image(monkeypatch):
    reset_overrides()
    monkeypatch.setenv("R2_ENDPOINT_URL", "http://minio:9000")
    monkeypatch.setenv("R2_PUBLIC_ENDPOINT_URL", "http://localhost:9000")
    monkeypatch.setenv("R2_BUCKET_NAME", "gen-fashion-images")
    get_settings.cache_clear()
    session_id = StyleSessionId(uuid4())
    repo = HistoryRepo(
        [
            _completed_session(
                "http://localhost:9000/gen-fashion-images/user-123/"
                "coordinates/result.jpg?X-Amz-Signature=old",
                session_id,
            ),
        ]
    )
    storage = FakeImageStorage()
    app.dependency_overrides[verify_firebase_token] = lambda: "user-123"
    app.dependency_overrides[get_styling_repository] = lambda: repo
    app.dependency_overrides[get_image_storage] = lambda: storage

    response = TestClient(app).delete(f"/sessions/{session_id}")

    assert response.status_code == 204
    assert repo.deleted == [("user-123", session_id)]
    assert storage.deleted == ["user-123/coordinates/result.jpg"]
    reset_overrides()
    get_settings.cache_clear()


def test_delete_session_returns_404_for_missing_or_unowned_session():
    reset_overrides()
    app.dependency_overrides[verify_firebase_token] = lambda: "user-123"
    app.dependency_overrides[get_styling_repository] = lambda: HistoryRepo([])

    response = TestClient(app).delete(f"/sessions/{uuid4()}")

    assert response.status_code == 404
    reset_overrides()


def test_select_source_accepts_shared_closet():
    reset_overrides()
    session_id = str(uuid4())
    app.dependency_overrides[verify_firebase_token] = lambda: "user-123"
    app.dependency_overrides[get_select_source_use_case] = lambda: SelectUseCase()
    client = TestClient(app)

    response = client.post(
        f"/sessions/{session_id}/source",
        json={
            "source": "SHARED_CLOSET",
            "sharedClosetId": "adult-01",
            "userPreference": {"occasion": "work", "colorPreference": "blue"},
        },
    )

    assert response.status_code == 202
    assert response.json() == {
        "session_id": session_id,
        "status": "SEARCHING",
        "source": "SHARED_CLOSET",
    }
    reset_overrides()


def test_select_source_maps_invalid_source_and_missing_session():
    reset_overrides()
    session_id = str(uuid4())
    app.dependency_overrides[verify_firebase_token] = lambda: "user-123"
    app.dependency_overrides[get_select_source_use_case] = lambda: SelectUseCase(
        ValueError("RAKUTEN is not available")
    )
    client = TestClient(app)

    assert client.post(
        f"/sessions/{session_id}/source",
        json={"source": "RAKUTEN", "userPreference": {}},
    ).status_code == 400

    app.dependency_overrides[get_select_source_use_case] = lambda: SelectUseCase(
        StyleSessionNotFound("missing")
    )
    assert client.post(
        f"/sessions/{session_id}/source",
        json={"source": "SHARED_CLOSET", "userPreference": {}},
    ).status_code == 404
    reset_overrides()


def test_select_source_maps_agent_trigger_failure():
    reset_overrides()
    session_id = str(uuid4())
    app.dependency_overrides[verify_firebase_token] = lambda: "user-123"
    app.dependency_overrides[get_select_source_use_case] = lambda: FailingSelectUseCase()
    client = TestClient(app)

    response = client.post(
        f"/sessions/{session_id}/source",
        json={"source": "SHARED_CLOSET", "userPreference": {}},
    )

    assert response.status_code == 502
    assert response.json()["detail"] == "Failed to start styling run"
    reset_overrides()


def test_select_source_returns_429_when_daily_generation_limit_reached():
    reset_overrides()
    session_id = str(uuid4())
    app.dependency_overrides[verify_firebase_token] = lambda: "user-123"
    app.dependency_overrides[get_select_source_use_case] = (
        lambda: DailyLimitSelectSourceRouteUseCase()
    )
    client = TestClient(app)

    response = client.post(
        f"/sessions/{session_id}/source",
        json={"source": "SHARED_CLOSET", "userPreference": {}},
    )

    assert response.status_code == 429
    assert response.json()["detail"] == (
        "Daily generation limit of 5 reached. Limit resets at midnight UTC."
    )
    reset_overrides()


def test_assist_session_accepts_anchor_items():
    reset_overrides()
    session_id = str(uuid4())
    app.dependency_overrides[verify_firebase_token] = lambda: "user-123"
    use_case = AssistRouteUseCase()
    app.dependency_overrides[get_assist_session_use_case] = lambda: use_case
    client = TestClient(app)

    response = client.post(
        f"/sessions/{session_id}/assist",
        json={
            "anchorItemIds": ["anchor-1", "anchor-2"],
            "userPreference": {"style": "clean", "gender": "female"},
        },
    )

    assert response.status_code == 202
    assert response.json() == {
        "session_id": session_id,
        "status": "SEARCHING",
        "source": "CLOSET",
    }
    user_id, called_session_id, anchor_ids, preference = use_case.calls[0]
    assert user_id == "user-123"
    assert called_session_id == session_id
    assert anchor_ids == ["anchor-1", "anchor-2"]
    assert preference.style == "clean"
    assert preference.gender == "female"
    reset_overrides()


def test_assist_session_maps_errors():
    reset_overrides()
    session_id = str(uuid4())
    app.dependency_overrides[verify_firebase_token] = lambda: "user-123"
    client = TestClient(app)
    payload = {"anchorItemIds": ["anchor-1"], "userPreference": {}}

    app.dependency_overrides[get_assist_session_use_case] = lambda: AssistRouteUseCase(
        ValueError("anchorItemIds must contain 1 to 3 items")
    )
    assert client.post(f"/sessions/{session_id}/assist", json=payload).status_code == 400

    app.dependency_overrides[get_assist_session_use_case] = lambda: AssistRouteUseCase(
        ValueError("Cannot select source from PROPOSING")
    )
    assert client.post(f"/sessions/{session_id}/assist", json=payload).status_code == 409

    app.dependency_overrides[get_assist_session_use_case] = lambda: AssistRouteUseCase(
        StyleSessionNotFound("missing")
    )
    assert client.post(f"/sessions/{session_id}/assist", json=payload).status_code == 404

    app.dependency_overrides[get_assist_session_use_case] = lambda: AssistRouteUseCase(
        DailyGenerationLimitExceeded("Daily generation limit of 5 reached.")
    )
    assert client.post(f"/sessions/{session_id}/assist", json=payload).status_code == 429
    reset_overrides()


def test_select_candidates_accepts_explicit_selection():
    reset_overrides()
    session_id = str(uuid4())
    app.dependency_overrides[verify_firebase_token] = lambda: "user-123"
    app.dependency_overrides[get_select_candidates_use_case] = (
        lambda: SelectCandidatesRouteUseCase()
    )
    response = TestClient(app).post(
        f"/sessions/{session_id}/select",
        json={"selectedItemIds": ["item-1"]},
    )

    assert response.status_code == 202
    assert response.json()["status"] == "PROPOSING"
    reset_overrides()


def test_select_candidates_returns_429_when_daily_generation_limit_reached():
    reset_overrides()
    session_id = str(uuid4())
    app.dependency_overrides[verify_firebase_token] = lambda: "user-123"
    app.dependency_overrides[get_select_candidates_use_case] = (
        lambda: DailyLimitSelectCandidatesRouteUseCase()
    )
    response = TestClient(app).post(
        f"/sessions/{session_id}/select",
        json={"selectedItemIds": ["item-1"]},
    )

    assert response.status_code == 429
    assert response.json()["detail"] == (
        "Daily generation limit of 5 reached. Limit resets at midnight UTC."
    )
    reset_overrides()


def test_stream_requires_ownership_and_returns_sse_backfill():
    reset_overrides()
    session_id = str(uuid4())
    app.dependency_overrides[verify_firebase_token] = lambda: "user-123"
    app.dependency_overrides[get_styling_repository] = lambda: StreamRepo(None)
    client = TestClient(app)

    assert client.get(f"/sessions/{session_id}/stream").status_code == 404

    app.dependency_overrides[get_styling_repository] = lambda: StreamRepo(StreamSession())
    response = client.get(f"/sessions/{session_id}/stream")

    assert response.status_code == 200
    assert "text/event-stream" in response.headers["content-type"]
    assert "event: session.snapshot" in response.text
    assert "event: agent.event" in response.text
    assert "event: session.completed" in response.text
    reset_overrides()


def test_stream_drains_events_after_terminal_status_race():
    reset_overrides()
    session_id = str(uuid4())
    app.dependency_overrides[verify_firebase_token] = lambda: "user-123"
    app.dependency_overrides[get_styling_repository] = lambda: TerminalRaceRepo()
    client = TestClient(app)

    response = client.get(f"/sessions/{session_id}/stream")

    assert response.status_code == 200
    assert "style_synthesizer" in response.text
    assert "coordinateImageUrl" in response.text
    assert response.text.index("style_synthesizer") < response.text.index("session.completed")
    reset_overrides()


def test_stream_emits_proposed_candidates_and_closes():
    reset_overrides()
    session_id = str(uuid4())
    app.dependency_overrides[verify_firebase_token] = lambda: "user-123"
    app.dependency_overrides[get_styling_repository] = lambda: StreamRepo(ProposedSession())

    response = TestClient(app).get(f"/sessions/{session_id}/stream")

    assert response.status_code == 200
    assert "event: session.proposed" in response.text
    assert '"item_id": "item-1"' in response.text
    reset_overrides()


def test_user_preference_request_carries_language_to_domain():
    from app.handlers.session_routes import UserPreferenceRequest

    request = UserPreferenceRequest.model_validate(
        {"colorPreference": "blue", "gender": "female", "language": "en"}
    )
    preference = request.to_domain()

    assert preference.language == "en"
    assert preference.color_preference == "blue"
    assert preference.gender == "female"


def test_select_candidates_returns_402_when_the_wallet_is_empty():
    # MV-3. The status must differ from the daily cap's 429: buying coins
    # fixes this refusal and does nothing for that one, so a client that
    # collapsed them would offer a purchase that resolves nothing.
    reset_overrides()
    session_id = str(uuid4())
    app.dependency_overrides[verify_firebase_token] = lambda: "user-123"
    app.dependency_overrides[get_select_candidates_use_case] = (
        lambda: NoCoinsSelectCandidatesRouteUseCase()
    )
    response = TestClient(app).post(
        f"/sessions/{session_id}/select",
        json={"selectedItemIds": ["item-1"]},
    )

    assert response.status_code == 402
    assert response.json()["detail"] == (
        "Insufficient coin balance: 0 available, 1 required."
    )
    reset_overrides()


def test_assist_returns_402_when_the_wallet_is_empty():
    reset_overrides()
    session_id = str(uuid4())
    app.dependency_overrides[verify_firebase_token] = lambda: "user-123"
    app.dependency_overrides[get_assist_session_use_case] = (
        lambda: NoCoinsAssistRouteUseCase()
    )
    response = TestClient(app).post(
        f"/sessions/{session_id}/assist",
        json={"anchorItemIds": ["item-1"], "userPreference": {}},
    )

    assert response.status_code == 402
    reset_overrides()


def test_the_two_refusals_do_not_share_a_status_code():
    # Stated as its own assertion so that collapsing them later fails here,
    # with a message naming the reason, rather than only in a client test.
    reset_overrides()
    session_id = str(uuid4())
    app.dependency_overrides[verify_firebase_token] = lambda: "user-123"
    client = TestClient(app)

    app.dependency_overrides[get_select_candidates_use_case] = (
        lambda: NoCoinsSelectCandidatesRouteUseCase()
    )
    no_coins = client.post(
        f"/sessions/{session_id}/select", json={"selectedItemIds": ["item-1"]}
    ).status_code

    app.dependency_overrides[get_select_candidates_use_case] = (
        lambda: DailyLimitSelectCandidatesRouteUseCase()
    )
    capped = client.post(
        f"/sessions/{session_id}/select", json={"selectedItemIds": ["item-1"]}
    ).status_code

    assert no_coins == 402
    assert capped == 429
    assert no_coins != capped
    reset_overrides()
