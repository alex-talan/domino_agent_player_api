import pytest

from fastapi.testclient import TestClient

from domino_player.app import create_app


def ok(tile: int, position: str) -> dict[str, object]:
    return {"tile": tile, "position": position, "reasoning": "So I preferred strategy 1."}


class ApiProvider:
    def __init__(self, *responses: object) -> None:
        self.responses = list(responses)
        self.call_count = 0
        self.retry_count = 0

    async def invoke_structured(self, messages, output_type):
        self.call_count += 1
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response


def test_play_returns_exact_legal_move_and_end_has_no_body(
    settings, game_request
) -> None:
    provider = ApiProvider(ok(2, "head"))
    with TestClient(create_app(settings, provider)) as client:
        response = client.post("/play", json=game_request)
        end_response = client.post("/end", json={"win": True})

    assert response.status_code == 200
    assert response.json() == {"tile": 2, "position": "head"}
    assert "reasoning" not in response.text
    assert end_response.status_code == 200
    assert end_response.content == b""
    assert provider.call_count == 1


def test_invalid_input_is_400_and_never_calls_model(settings, game_request) -> None:
    provider = ApiProvider(ok(2, "head"))
    game_request["your_tiles"] = [True]

    with TestClient(create_app(settings, provider)) as client:
        response = client.post("/play", json=game_request)

    assert response.status_code == 400
    assert response.json()["error"] == "invalid_request"
    assert provider.call_count == 0


def test_end_does_not_block_later_turn_and_does_not_call_model(
    settings, game_request
) -> None:
    provider = ApiProvider(ok(2, "head"))
    with TestClient(create_app(settings, provider)) as client:
        assert client.post("/end", json={"win": False}).status_code == 200
        assert client.post("/end", json={"win": False}).status_code == 200
        response = client.post("/play", json=game_request)

    assert response.status_code == 200
    assert provider.call_count == 1


def test_each_request_uses_its_own_authoritative_hand(settings, game_request) -> None:
    provider = ApiProvider(
        ok(2, "head"),
        ok(11, "tail"),
    )
    with TestClient(create_app(settings, provider)) as client:
        first = client.post("/play", json=game_request)
        game_request["your_tiles"] = [11]
        second = client.post("/play", json=game_request)

    assert first.json() == {"tile": 2, "position": "head"}
    assert second.json() == {"tile": 11, "position": "tail"}
    assert provider.call_count == 2


def test_history_null_for_another_player_is_accepted(settings, game_request) -> None:
    game_request["p2"] = None
    provider = ApiProvider(ok(2, "head"))
    with TestClient(create_app(settings, provider)) as client:
        response = client.post("/play", json=game_request)

    assert response.status_code == 200


@pytest.mark.parametrize(
    "overrides",
    [
        {"to_play": "p1"},
        {"to_play": "p2"},
        {"to_play": "p3"},
        {"your_tiles": [0, 3]},
    ],
)
def test_invalid_opening_never_calls_model(settings, opening_request, overrides) -> None:
    opening_request.update(overrides)
    provider = ApiProvider()
    with TestClient(create_app(settings, provider)) as client:
        response = client.post("/play", json=opening_request)

    assert response.status_code == 400
    assert response.json()["error"] == "invalid_request"
    assert provider.call_count == 0


@pytest.mark.parametrize(
    ("responses", "calls"),
    [
        ([ok(27, "head")], 1),
        ([ok(0, "head"), ok(27, "head")], 2),
        ([ok(-1, ""), ok(27, "tail")], 2),
        ([RuntimeError("unavailable")], 1),
    ],
)
def test_opening_is_double_six_including_repair_and_fallback(
    settings, opening_request, responses, calls
) -> None:
    provider = ApiProvider(*responses)
    with TestClient(create_app(settings, provider)) as client:
        response = client.post("/play", json=opening_request)

    assert response.status_code == 200
    assert response.json() == {"tile": 27, "position": "head"}
    assert provider.call_count == calls


GAME_ID = "f47ac10b-58cc-4372-a567-0e02b2c3d479"


def test_master_shaped_play_and_end_payloads_are_accepted(
    settings, game_request
) -> None:
    # Exact field set sent by master_api PlayerHttpClient (domino-master.md, Step 5).
    provider = ApiProvider(ok(2, "head"))
    master_play = {**game_request, "game_id": GAME_ID, "turn": 3}
    master_end = {"win": False, "your_tiles": [0, 14, 19], "game_id": GAME_ID, "turn": 25}
    with TestClient(create_app(settings, provider)) as client:
        play = client.post("/play", json=master_play)
        end = client.post("/end", json=master_end)
        empty_hand_end = client.post("/end", json={**master_end, "your_tiles": []})

    assert play.status_code == 200
    assert play.json() == {"tile": 2, "position": "head"}
    assert end.status_code == 200
    assert empty_hand_end.status_code == 200


def test_diagnostic_fields_are_not_rendered_into_the_prompt(
    settings, game_request
) -> None:
    captured: list[object] = []

    class CapturingProvider(ApiProvider):
        async def invoke_structured(self, messages, output_type):
            captured.extend(messages)
            return await super().invoke_structured(messages, output_type)

    provider = CapturingProvider(ok(2, "head"))
    with TestClient(create_app(settings, provider)) as client:
        client.post("/play", json={**game_request, "game_id": GAME_ID, "turn": 3})

    rendered = " ".join(str(message) for message in captured)
    assert '"your_tiles":[2,11]' in rendered
    assert GAME_ID not in rendered
    assert '"turn"' not in rendered


@pytest.mark.parametrize(
    "extra",
    [
        {"turn": 0},
        {"turn": -1},
        {"turn": "3"},
        {"game_id": "not-a-uuid"},
        {"unexpected": "field"},
    ],
)
def test_invalid_diagnostic_fields_are_400(settings, game_request, extra) -> None:
    provider = ApiProvider(ok(2, "head"))
    with TestClient(create_app(settings, provider)) as client:
        response = client.post("/play", json={**game_request, **extra})

    assert response.status_code == 400
    assert provider.call_count == 0


@pytest.mark.parametrize(
    "payload",
    [
        {"win": True, "your_tiles": [1, 1]},
        {"win": True, "your_tiles": [28]},
        {"win": True, "your_tiles": [0, 1, 2, 3, 4, 5, 6, 7]},
        {"win": True, "turn": 0},
        {"win": True, "unexpected": 1},
    ],
)
def test_invalid_end_payloads_are_400(settings, payload) -> None:
    with TestClient(create_app(settings, ApiProvider())) as client:
        assert client.post("/end", json=payload).status_code == 400


def test_offline_provider_plays_the_logged_fallback(settings, game_request, caplog) -> None:
    from domino_player.config import create_provider
    from dataclasses import replace

    offline = create_provider(replace(settings, provider="offline"))
    with caplog.at_level("INFO"), TestClient(create_app(settings, offline)) as client:
        response = client.post("/play", json=game_request)

    assert response.status_code == 200
    assert response.json() == {"tile": 11, "position": "tail"}
    assert "source=fallback" in caplog.text
    assert "failure_category=OfflineProviderError" in caplog.text


@pytest.mark.parametrize(
    "outcome",
    [
        {"player": "p0", "reason": "domino", "winning_team": "Team0"},
        {"player": "p3", "reason": "blocked", "winning_team": "Team1"},
        {"player": "p2", "reason": "forfeit", "winning_team": "Team1"},
        {"reason": "no_contest", "winning_team": None},
        {},
    ],
)
def test_end_accepts_master_outcome_details(settings, outcome, caplog) -> None:
    payload = {"win": True, "your_tiles": [], "game_id": GAME_ID, "turn": 9, **outcome}
    with caplog.at_level("INFO"), TestClient(create_app(settings, ApiProvider())) as client:
        response = client.post("/end", json=payload)

    assert response.status_code == 200
    expected_reason = outcome.get("reason") or "unavailable"
    assert f"reason={expected_reason}" in caplog.text


@pytest.mark.parametrize(
    "outcome",
    [
        {"player": "p4"},
        {"player": "P0"},
        {"reason": "timeout"},
        {"winning_team": "Team2"},
        {"winning_team": 1},
    ],
)
def test_end_rejects_invalid_outcome_details(settings, outcome) -> None:
    with TestClient(create_app(settings, ApiProvider())) as client:
        assert client.post("/end", json={"win": True, **outcome}).status_code == 400
