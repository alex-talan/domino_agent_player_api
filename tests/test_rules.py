from pydantic import ValidationError
import pytest

from domino_player.models import PlayRequest
from domino_player.rules import (
    TILES,
    choose_fallback,
    compute_next_player_fails,
    compute_team_context,
    enumerate_legal_moves,
    next_active_player,
    tile_points,
)

USER_EXAMPLE = {
    "table": [10, 22, 19, 3],
    "head": 1,
    "tail": 0,
    "p0": [22, 10],
    "p1": [19],
    "p2": [-1],
    "p3": [3],
    "to_play": "p1",
    "your_tiles": [11, 4, 18, 13, 1, 6],
}


def test_next_player_fails_from_specified_example() -> None:
    request = PlayRequest.model_validate(USER_EXAMPLE)

    assert next_active_player(request) == "p2"
    assert compute_next_player_fails(request) == [3, 4]


def test_next_player_fails_is_empty_without_passes() -> None:
    request = make_request(
        table=[22, 19],
        head=3,
        tail=4,
        p0=[22],
        p1=[19],
        to_play="p2",
        your_tiles=[23],
    )

    assert compute_next_player_fails(request) == []


def test_next_player_fails_skips_disqualified_next_player() -> None:
    # p2 is disqualified, so p3 follows p1; p3 passed on ends {4, 3}.
    request = make_request(
        table=[22, 19, 10],
        head=1,
        tail=4,
        p0=[22, 10],
        p1=[19],
        p2=None,
        p3=[-1],
        to_play="p1",
        your_tiles=[11],
    )

    assert next_active_player(request) == "p3"
    assert compute_next_player_fails(request) == [3, 4]


def test_next_player_fails_is_empty_when_no_other_player_is_active() -> None:
    request = make_request(
        table=[22], head=4, tail=4, p0=[22], p1=None, p2=None, p3=None,
        to_play="p0", your_tiles=[23],
    )

    assert next_active_player(request) is None
    assert compute_next_player_fails(request) == []


@pytest.mark.parametrize(("ends", "expected"), [((5, 5), [5]), ((3, 3), [3])])
def test_next_player_fails_wraps_around_and_resolves_ambiguity_with_current_ends(
    ends: tuple[int, int], expected: list[int]
) -> None:
    # (3,5) placed on ends {3,5} leaves either {5,5} or {3,3}; p0 then passes.
    # The current ends disambiguate which replay branch really happened.
    request = make_request(
        table=[18, 19, 23, 20],
        head=ends[0],
        tail=ends[1],
        p0=[18, -1],
        p1=[19],
        p2=[23],
        p3=[20],
        to_play="p3",
        your_tiles=[0],
    )

    assert next_active_player(request) == "p0"
    assert compute_next_player_fails(request) == expected


def make_request(**overrides: object) -> PlayRequest:
    payload: dict[str, object] = {
        "table": [],
        "head": None,
        "tail": None,
        "p0": [],
        "p1": [],
        "p2": [],
        "p3": [],
        "to_play": "p0",
        "your_tiles": [27],
    }
    payload.update(overrides)
    return PlayRequest.model_validate(payload)


def test_catalogue_and_tile_zero_are_preserved() -> None:
    assert len(TILES) == 28
    assert TILES[0] == (0, 0)
    assert tile_points(0) == 0
    request = make_request(table=[6, 27], head=0, tail=6, your_tiles=[0])
    assert [(move.tile, move.position) for move in enumerate_legal_moves(request)] == [
        (0, "head"),
    ]


def test_empty_table_requires_double_six_at_head() -> None:
    moves = enumerate_legal_moves(make_request(your_tiles=[0, 3, 27]))

    assert [(move.tile, move.position) for move in moves] == [
        (27, "head"),
    ]
    assert moves[0].resulting_head == 6
    assert moves[0].resulting_tail == 6
    assert moves[0].points == 12
    assert choose_fallback(moves).model_dump() == {"tile": 27, "position": "head"}


@pytest.mark.parametrize(
    ("player", "team", "teammate", "opponents"),
    [
        ("p0", "Team0", "p2", ["p1", "p3"]),
        ("p1", "Team1", "p3", ["p0", "p2"]),
        ("p2", "Team0", "p0", ["p1", "p3"]),
        ("p3", "Team1", "p1", ["p0", "p2"]),
    ],
)
def test_team_membership_is_derived_from_current_identity(
    player: str, team: str, teammate: str, opponents: list[str]
) -> None:
    request = make_request(
        table=[27], head=6, tail=6, your_tiles=[0], to_play=player,
    )
    context = compute_team_context(request)

    assert context["team"] == team
    assert context["teammate"] == teammate
    assert context["opponents"] == opponents
    assert context["next_player"] == ("p1", "p2", "p3", "p0")[int(player[1])]
    assert context["next_player_is_teammate"] is False
    assert context["block_comparison_player"] == context["next_player"]
    assert context["block_comparison_player"] in opponents


def test_next_active_player_can_be_teammate_after_disqualification() -> None:
    request = make_request(
        table=[27], head=6, tail=6, your_tiles=[0], p0=[27], p1=None, p2=[-1],
    )

    assert compute_team_context(request)["next_player"] == "p2"
    assert compute_team_context(request)["next_player_is_teammate"] is True
    # The Master still compares a block against the fixed next seat, even though it is disqualified.
    assert compute_team_context(request)["block_comparison_player"] == "p1"
    assert compute_next_player_fails(request) == [6]


def test_team_context_without_another_active_player() -> None:
    request = make_request(p1=None, p2=None, p3=None)

    assert compute_team_context(request)["next_player"] is None
    assert compute_team_context(request)["next_player_is_teammate"] is False
    assert compute_team_context(request)["block_comparison_player"] == "p1"


def test_double_six_is_not_mandatory_after_opening() -> None:
    request = make_request(table=[6], head=0, tail=6, your_tiles=[0, 27])

    assert {(move.tile, move.position) for move in enumerate_legal_moves(request)} == {
        (0, "head"), (27, "tail"),
    }


def test_both_ends_are_enumerated_independently() -> None:
    request = make_request(
        table=[1],
        head=0,
        tail=6,
        your_tiles=[2, 12, 27],
    )

    moves = enumerate_legal_moves(request)
    actual = {(move.tile, move.position) for move in moves}

    assert actual == {(2, "head"), (12, "tail"), (27, "tail")}
    assert next(move for move in moves if move.tile == 2).resulting_head == 2


def test_double_can_play_at_both_matching_ends() -> None:
    request = make_request(
        table=[1],
        head=1,
        tail=1,
        your_tiles=[7],
    )

    assert {(move.tile, move.position) for move in enumerate_legal_moves(request)} == {
        (7, "head"),
        (7, "tail"),
    }
    assert choose_fallback(enumerate_legal_moves(request)).position == "head"


def test_no_legal_tile_has_only_pass() -> None:
    request = make_request(table=[1], head=0, tail=1, your_tiles=[27])
    moves = enumerate_legal_moves(request)

    assert [(move.tile, move.position) for move in moves] == [(-1, "")]
    assert moves[0].points == 0
    assert moves[0].resulting_head == 0
    assert moves[0].resulting_tail == 1


def test_fallback_uses_points_then_identifier_then_head() -> None:
    request = make_request(
        table=[1],
        head=0,
        tail=1,
        your_tiles=[2, 3, 8, 9],
    )
    moves = enumerate_legal_moves(request)

    # Tile 9 is a legal 1-3 tile at the tail; tile 2 is 0-2 at the head.
    # The higher-points tile wins, regardless of strategy for normal decisions.
    fallback = choose_fallback(moves)

    assert (fallback.tile, fallback.position) == (9, "tail")


@pytest.mark.parametrize(
    "overrides",
    [
        {"table": [28]},
        {"your_tiles": [True]},
        {"table": [], "head": 0},
        {"table": [1], "head": None, "tail": 1},
        {"table": [1], "your_tiles": [1]},
        {"p0": None},
        {"to_play": "p0", "p0": None},
        {"your_tiles": []},
        {"extra": "not accepted"},
        {"your_tiles": [0, 3]},
        {"to_play": "p1"},
        {"to_play": "p2"},
        {"to_play": "p3"},
    ],
)
def test_invalid_request_shapes_are_rejected(overrides: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        make_request(**overrides)
