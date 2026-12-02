from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, TypedDict

from domino_player.models import MoveResponse, PlayRequest

TILES: tuple[tuple[int, int], ...] = (
    (0, 0),
    (0, 1),
    (0, 2),
    (0, 3),
    (0, 4),
    (0, 5),
    (0, 6),
    (1, 1),
    (1, 2),
    (1, 3),
    (1, 4),
    (1, 5),
    (1, 6),
    (2, 2),
    (2, 3),
    (2, 4),
    (2, 5),
    (2, 6),
    (3, 3),
    (3, 4),
    (3, 5),
    (3, 6),
    (4, 4),
    (4, 5),
    (4, 6),
    (5, 5),
    (5, 6),
    (6, 6),
)


@dataclass(frozen=True)
class LegalMove:
    tile: int
    position: Literal["head", "tail", ""]
    points: int
    resulting_head: int | None
    resulting_tail: int | None

    def response(self) -> MoveResponse:
        return MoveResponse(tile=self.tile, position=self.position)

    def prompt_item(self) -> dict[str, int | str | None]:
        return {
            "tile": self.tile,
            "position": self.position,
            "points": self.points,
            "resulting_head": self.resulting_head,
            "resulting_tail": self.resulting_tail,
        }


def tile_points(tile_id: int) -> int:
    left, right = TILES[tile_id]
    return left + right


def enumerate_legal_moves(request: PlayRequest) -> list[LegalMove]:
    moves: list[LegalMove] = []

    if not request.table:
        return [LegalMove(27, "head", 12, 6, 6)]

    assert request.head is not None and request.tail is not None
    for tile_id in request.your_tiles:
        left, right = TILES[tile_id]
        points = left + right
        if left == request.head:
            moves.append(
                LegalMove(tile_id, "head", points, right, request.tail)
            )
        elif right == request.head:
            moves.append(
                LegalMove(tile_id, "head", points, left, request.tail)
            )
        if left == request.tail:
            moves.append(
                LegalMove(tile_id, "tail", points, request.head, right)
            )
        elif right == request.tail:
            moves.append(
                LegalMove(tile_id, "tail", points, request.head, left)
            )

    if not moves:
        moves.append(
            LegalMove(-1, "", 0, request.head, request.tail)
        )
    return moves


PLAYERS = ("p0", "p1", "p2", "p3")


class TeamContext(TypedDict):
    team: str
    teammate: str
    opponents: list[str]
    next_player: str | None
    next_player_is_teammate: bool
    block_comparison_player: str


def compute_team_context(request: PlayRequest) -> TeamContext:
    index = PLAYERS.index(request.to_play)
    teammate = PLAYERS[(index + 2) % len(PLAYERS)]
    next_player = next_active_player(request)
    return {
        "team": f"Team{index % 2}",
        "teammate": teammate,
        "opponents": [
            player for offset, player in enumerate(PLAYERS) if offset % 2 != index % 2
        ],
        "next_player": next_player,
        "next_player_is_teammate": next_player == teammate,
        # The Master's block comparison always uses the fixed next seat, even if disqualified.
        "block_comparison_player": PLAYERS[(index + 1) % len(PLAYERS)],
    }


@dataclass(frozen=True)
class _ReplayBranch:
    head: int | None
    tail: int | None
    fails: frozenset[int]


def next_active_player(request: PlayRequest) -> str | None:
    start = PLAYERS.index(request.to_play)
    for offset in range(1, len(PLAYERS)):
        candidate = PLAYERS[(start + offset) % len(PLAYERS)]
        if getattr(request, candidate) is not None:
            return candidate
    return None


def compute_next_player_fails(request: PlayRequest) -> list[int]:
    """Return the sorted numbers the next active player is known not to hold.

    The public histories are interleaved in turn order (p0..p3, skipping
    disqualified players) and replayed. Because past positions and the opening
    orientation are not recorded, every plausible table-end state is tracked as
    a branch. A pass by the next player means they held neither exposed end at
    that time. Only numbers certain in every plausible branch are returned. When
    lost or inconsistent history makes a play impossible, evidence gathered
    before that point is kept.
    """
    next_player = next_active_player(request)
    if next_player is None:
        return []

    histories = {
        player: history
        for player in PLAYERS
        if (history := getattr(request, player)) is not None
    }
    rounds = max((len(history) for history in histories.values()), default=0)
    timeline = [
        (player, histories[player][index])
        for index in range(rounds)
        for player in PLAYERS
        if player in histories and index < len(histories[player])
    ]

    live = [_ReplayBranch(None, None, frozenset())]
    dead: list[_ReplayBranch] = []
    for player, entry in timeline:
        successors: list[_ReplayBranch] = []
        for branch in live:
            if entry == -1:
                fails = branch.fails
                if player == next_player and branch.head is not None:
                    fails = fails | {branch.head, branch.tail}  # type: ignore[arg-type]
                successors.append(_ReplayBranch(branch.head, branch.tail, fails))
                continue
            placed = _place_tile(branch, entry)
            if placed:
                successors.extend(placed)
            else:
                dead.append(branch)
        live = list(dict.fromkeys(successors))
        if not live:
            break

    consistent = [
        branch
        for branch in live
        if branch.head == request.head and branch.tail == request.tail
    ]
    candidates = consistent or live or dead
    if not candidates:
        return []
    return sorted(frozenset.intersection(*(branch.fails for branch in candidates)))


def _place_tile(branch: _ReplayBranch, tile_id: int) -> list[_ReplayBranch]:
    left, right = TILES[tile_id]
    if branch.head is None or branch.tail is None:
        return [
            _ReplayBranch(left, right, branch.fails),
            _ReplayBranch(right, left, branch.fails),
        ]
    placed: list[_ReplayBranch] = []
    for value, other in ((left, right), (right, left)):
        if value == branch.head:
            placed.append(_ReplayBranch(other, branch.tail, branch.fails))
        if value == branch.tail:
            placed.append(_ReplayBranch(branch.head, other, branch.fails))
    return placed


def choose_fallback(moves: list[LegalMove]) -> MoveResponse:
    best = min(
        moves,
        key=lambda move: (-move.points, move.tile, 0 if move.position == "head" else 1),
    )
    return best.response()
