# GenAI Domino Player — Functional Specification

## Objective

Build a single Python FastAPI Player API. On each valid turn, construct a context from the Master's request, send the system and player prompts to an LLM through the supplied AI-Core starter kit, and return the LLM's selected legal move.

The objective is to win as a team. Team0 is `p0` and `p2`; Team1 is `p1` and `p3`. Either teammate emptying their hand wins for the whole team. On a blocked table, only the blocker and the next player are compared as described below. The LLM may use public history to choose among legal moves, but teammates do not exchange private hands or messages.

## Repository layout

```text
ai-core/                         Existing starter kit/source; inspect before implementation
src/                             FastAPI application and player logic; use the right skill
prompts/
    domino-system.md             System instructions
    domino-player.md             Per-turn template
docs/specs/
    domino-genai-player.md       This specification
tests/                           Tests for rules, API and LLM integration boundaries
CLAUDE.MD                        Coding instructions
Dockerfile                      Player image using the same Python entry point
compose.yaml                    Two same-team Player API instances
```

AI-Core is an implementation dependency, not a runtime prompt. Reuse its existing model configuration, provider adapters and structured-output facilities where available. Its source is not supplied with this document; do not assume package names, imports, interfaces, Python versions, or provider support. Determine these by inspecting `ai-core/`. Keep game-specific logic in `src/`. 

## Master integration

The Master has four configured Player API addresses and owns all game state. An external caller triggers the Master's `POST /start`. The Master distributes seven of the 28 tiles to each player in memory, always assigning tile 27 `(6,6)` to `p0`, then calls players sequentially, starting with `p0`. The opening move must be tile 27 at `head`.

Implement only the required player callbacks: `POST /play` and `POST /end`. API fields must retain the exact names below.

### POST /play

```json
{
  "table": [],
  "head": null,
  "tail": null,
  "p0": [],
  "p1": [],
  "p2": [],
  "p3": [],
  "to_play": "p0",
  "your_tiles": [3, 14, 0, 7, 19, 11, 27]
}
```

| Field | Meaning |
|---|---|
| `table` | Tile identifiers in spatial table order, not necessarily chronological order. |
| `head`, `tail` | Available end values; both null when the table is empty. |
| `p0`–`p3` | Per-player chronological move histories. -1 means pass; null means disqualified. Earlier history may be lost when a player becomes null. |
| `to_play` | Identity of the player called, one of `p0`–`p3`. |
| `your_tiles` | Authoritative remaining hand for this turn. Initially seven; reduced by the Master after accepted plays. |

The Master also sends two optional diagnostic fields that are not shown above:

| Field | Meaning |
|---|---|
| `game_id` | Game identifier assigned by the Master (UUID string). Log it; never use it for move selection. |
| `turn` | Positive integer turn number within the game, starting at 1 and incremented for every requested play. Log it. |

Both may be omitted or null. They are not part of the decision context and are not rendered into prompts.

Return HTTP 200 with exactly these two fields:

```json
{"tile": 27, "position": "head"}
```

When no move exists, return:

```json
{"tile": -1, "position": ""}
```

A pass is forbidden if any legal move exists. The Master disqualifies cheating players and players whose API times out. If `p0` fails the opening, the Master ends the game as a forfeit (Team1 wins) and never sends an empty-table request to `p1`–`p3`. The Master owns the final legality decision and table orientation.

### POST /end

Accept `{"win": true}` or `{"win": false}` plus the optional fields `your_tiles` (the recipient's final hand: zero to seven unique identifiers from 0 to 27), `game_id` (UUID string), `turn` (positive integer), `player` (`p0`–`p3`, the recipient seat), `reason` (`domino`, `blocked`, `forfeit` or `no_contest`) and `winning_team` (`Team0`, `Team1` or null). Invalid values return HTTP 400; any other property is still rejected. Record/log the supplied team outcome, including the optional diagnostics when present, and return HTTP 200 with no body. Both teammates belong to the winning team, regardless of which player finished or won the blocked comparison. Repeated notifications are harmless. No model call is necessary for this endpoint.

The first player who empties their hand wins for their entire team. In a blocked game, the blocker is the last player to place a tile, not the last to pass. The Master compares only that player's remaining pip total with the remaining pip total of the player to their right: the fixed next seat in turn order (`p0`→`p1`→`p2`→`p3`→`p0`), even if that seat is disqualified (then the other contender wins). The lower total wins for that player's team. On equal totals, the blocker's team wins; there is no tied/shared result between teams. Do not sum teammates' hands or compare the minimum across all four players.

Disqualified players' tiles leave play; team membership remains fixed. Block detection and adjudication when players are disqualified remain the Master's responsibility. The Player does not implement end detection or calculate a winner from unavailable private hands.

## Tile catalogue

All parties use zero-based identifiers in exactly this order:

```python
TILES = [
    (0,0), (0,1), (0,2), (0,3), (0,4), (0,5), (0,6),
    (1,1), (1,2), (1,3), (1,4), (1,5), (1,6),
    (2,2), (2,3), (2,4), (2,5), (2,6),
    (3,3), (3,4), (3,5), (3,6),
    (4,4), (4,5), (4,6), 
    (5,5), (5,6), 
    (6,6)
]
```

Tile points equal its two numbers' sum. Identifier 0 is a genuine tile; -1 is only a pass. Doubles have no bonus or special placement rule except the mandatory `(6,6)` opening. Tiles can be flipped. There is no drawing. Team membership is fixed as specified above.

## Request validation and legal moves

Validate before building any prompt or invoking the LLM:

- All documented fields are required except the optional diagnostic fields `game_id` and `turn`; reject invalid input with HTTP 400 using a consistent error body. Configure FastAPI validation handlers accordingly.
- `table` and `your_tiles` contain distinct integer identifiers from 0 to 27, with no overlap. Booleans and numeric strings are not integer identifiers.
- `your_tiles` contains one to seven tiles. An empty hand is an invalid turn request: the Master should already have ended the game.
- `head` and `tail` are both null for an empty table, or both strict integers from 0 to 6 for a nonempty table.
- Each history is null or an array of strict integer entries from -1 to 27. `to_play` is one of the four identities and its history is not null.
- An empty table requires `to_play: "p0"` and tile 27 in `your_tiles`; otherwise reject with HTTP 400 before any model call. Do not retrospectively validate a complete opening chronology from potentially lost histories on a nonempty table.
- Reject unexpected request properties (anything not documented here, including in the Master's contract, `domino-master.md` Step 5); do not forward arbitrary client text into prompts. Histories are context, not an alternative source for reconstructing the hand.

Compute legal moves in Python independently of the LLM. On an empty table the only legal move is `(27, head)`, resulting in ends `(6,6)`. Still invoke the LLM for that valid forced move; invalid output uses the usual bounded repair/fallback, which can only return tile 27 at `head`. Otherwise include a `(tile, head)` move if the tile contains `head`, and a `(tile, tail)` move if it contains `tail`. Include both when both apply. The only permitted move when this list is empty is `(-1, "")`.

Use the supplied ends; a list of un-oriented identifiers alone does not specify which end of each tile faces outward.

## Per-turn agent workflow

1. Validate the Master request and compute legal moves.
2. Build a fresh context: rules and full catalogue in the system prompt; raw validated state, decoded hand and points, decoded table, legal moves and their resulting ends in the player prompt.
3. Render `prompts/domino-player.md` by replacing its four literal placeholder tokens with serialized JSON. Do not use unrestricted formatting over the JSON examples in either prompt. Do not insert credentials or repository contents.
4. Send `domino-system.md` as a system message and the rendered player prompt as a user message through the AI-Core integration. No conversation history carries over between turns. A valid no-move turn still goes to the LLM, with only the pass available, to meet the per-turn model-decision requirement.
5. Request structured JSON matching the LLM response schema (`tile`, `position`, `reasoning`). Where the selected provider lacks schema-constrained output, parse its JSON and perform the same strict local validation. Never execute generated code or use eval.
6. Validate the model response syntactically and against the locally computed move list. A response with extra keys, missing or blank reasoning, an unowned tile, wrong end, unjustified pass, or non-JSON prose is invalid. Do not silently extract a different move from explanatory text.
7. Log the accepted LLM `reasoning` locally to the console as plain text, then return only `tile` and `position`. Do not return model reasoning or diagnostics to the Master.

This is a single bounded decision agent per API instance. It needs no web access, tools, inter-player communication, or autonomous loop. The model returns a short strategy summary in `reasoning`, used only for local console logging, not detailed internal deliberation. Its strategy must target team success, support its teammate and use the blocker-versus-next-player comparison when considering a block.

### Context structure

Replace `{{GAME_STATE_JSON}}` with exactly the validated request object. Replace `{{DECODED_CONTEXT_JSON}}` with an object containing `hand` entries (`tile`, `values`, `points`) in `your_tiles` order, `table` entries (`tile`, `values`) in table order, and `team_context`. The values are catalogue values, not oriented tile ends. `team_context` contains `team` (`Team0` or `Team1`), `teammate`, `opponents` (the two opposing IDs), `next_player` (next active ID or null), `next_player_is_teammate` (boolean) and `block_comparison_player` (the fixed next seat, `p{(i+1) mod 4}`, even when disqualified). `next_player` answers who plays next and is used with NEXT PLAYER FAILS. `block_comparison_player` is the seat whose remaining pips would be compared with this player's if this player's tile blocked the table. It is always an opponent and differs from `next_player` only after disqualifications. Derive it anew from `to_play` and null histories; do not add fields to the Master's request/response.

Replace `{{LEGAL_MOVES_JSON}}` with an array of objects containing `tile`, `position`, `points`, `resulting_head`, and `resulting_tail`. For a first move use its catalogue pair as the resulting ends and return `head`. For a matching end, replace that end with the tile's other number. A pass has zero points and unchanged ends. These annotations must be produced by Python, not inferred from model output.

Replace `{{NEXT_PLAYER_FAILS}}` with the sorted JSON array returned by `compute_next_player_fails`: the numbers the next active player (cyclic order after `to_play`, skipping null histories) is known not to hold. Every pass by that player on a nonempty table proves they lack both exposed ends at that moment. The function replays the non-null histories round by round in p0–p3 order, branching over each possible placement of every tile, keeps branches consistent with the current `head`/`tail`, and returns only numbers proven on all of them. An empty array means no deduction. Exposing such a number on a move denies that end to the next player. After disqualifications the next active player may be a teammate; do not automatically treat denying their ends as advantageous.

The model may reason about possible holdings from visible plays and passes, but those are uncertain inferences, including for its teammate. Move ordering alone does not determine every historical placement; missing histories further limit deductions. Never fabricate a historical state or hidden hand.

## Output schema

LLM response (the `/play` HTTP response stays exactly `{"tile", "position"}`):

```json
{
  "type": "object",
  "properties": {
    "tile": {"type": "integer", "minimum": -1, "maximum": 27},
    "position": {"type": "string", "enum": ["head", "tail", ""]},
    "reasoning": {"type": "string", "minLength": 1, "maxLength": 4000}
  },
  "required": ["tile", "position", "reasoning"],
  "additionalProperties": false
}
```

Schema compliance alone is insufficient: always enforce legal-move membership. A tile -1 requires an empty position and no available tile; a nonnegative tile requires a legal end.

## Deadlines and failure behavior

Use a configured total turn budget shorter than the Master's HTTP timeout, with response/network margin. Require deployment-specific values; the Master specification supplies no numerical timeout. Model invocation, adapter retries, optional repair, and parsing all share that budget. Disable or bound hidden provider retries. Cancel remaining work when the client disconnects or the deadline expires, as supported by the stack.

Allow at most one repair call for malformed or illegal model output, only if budget remains. Reuse the same prompts with a short application-generated correction stating the violated rule and asking for a legal JSON response. Do not echo arbitrary invalid model content into the correction.

If the provider fails, times out, returns invalid output after repair, or there is insufficient remaining budget, return a deterministic legal fallback before the Master deadline. Choose the highest-points legal tile, breaking ties by lowest identifier, then `head` before `tail`. If none is legal, pass. This fallback is an operational exception, not the agent's default strategy. Log its source explicitly. A valid incoming request must not be answered with an illegal pass because the LLM failed.

Invalid startup configuration fails startup. Do not silently run with missing prompts, unavailable AI-Core dependencies, or missing credentials. Runtime provider failures use the fallback policy above. Leave the model/provider configurable through the actual AI-Core facilities discovered during implementation. A test-only `offline` provider value may be offered for integration and smoke tests: it never contacts a model, so every turn uses the logged deterministic fallback. It must be selected explicitly and never be a default.

## State, observability, and configuration

Move selection is stateless across turns and games. The same instance may serve different identities because `to_play` supplies the identity. Do not reject turns because a previous `/end` occurred; there is no game/session identifier for such correlation. No database is required. Identical requests can yield different LLM moves, but must always yield legal moves.

Use environment configuration for provider/model, credentials, total deadline, model-generation settings where supported, and bind address/port. Document actual names after inspecting AI-Core. Keep credentials out of Git, prompts and logs. Load prompts relative to a configured project/package root, not the current working directory.

Log a locally generated request correlation ID, current player, selected move, decision source (`llm` or `fallback`), elapsed time, retry count and sanitized failure category; token usage when available. Do not claim a shared game ID or log secrets. For LLM decisions, also log the model's `reasoning` explanation to the console as plain text; fallback decisions have none. Never send it to the Master or persist it. Default model settings should favor stable structured responses where supported, without promising determinism.

## Acceptance criteria

- API payloads and result callbacks match the Master contract exactly, including null histories and passes.
- First-turn and later-turn context rendering includes the current hand, identity and correct legal moves; no unresolved placeholders remain.
- Team context identifies the correct partner and opponents for all four identities, including when the next active player is a teammate.
- Opening requests from another identity or without tile 27 are rejected before model invocation. Valid opening requests always return tile 27 at head, including repair and provider-failure paths.
- Runtime prompts describe team finishing wins, the two-player blocked comparison and the blocker's tie advantage, not individual or team-sum scoring.
- Model calls use the supplied prompts and actual AI-Core adapter; API tests mock the adapter and do not spend real tokens by default.
- A legal LLM choice is honored even if it is not the highest-points choice.
- Both-end moves, doubles, tile 0, sole legal move, and no-move turns validate correctly.
- Repeated requests do not mutate a cached hand; subsequent requests use their own `your_tiles`.
- Malformed requests never invoke the LLM.
- Prose, extra keys, fabricated identifiers, illegal ends and unjustified passes trigger bounded repair/fallback.
- Timeout and provider-failure tests demonstrate fallback within the configured total budget; no unbounded adapter retries occur.
- End notifications are idempotent and require no model call. A later valid turn is accepted.
- Prompt file loading works from another working directory. Startup detects missing configuration.
- Optional live smoke tests are explicitly enabled and separate from ordinary automated tests. Evaluate live outputs for legality, latency and fallback rate; winning is a measured outcome, not a guaranteed acceptance condition.

## Startup modes

The native single-player entry point remains:

```powershell
$env:PYTHONPATH = (Resolve-Path .\ai-core).Path + ";" + (Resolve-Path .\src).Path
python -m domino_player
```

The container image uses the same module and AI-Core source. Compose starts two independent APIs for Team0 (`p0` and `p2`), on host ports 8000 and 8002. Configure the Master's four player addresses accordingly; the other team's APIs are external to this pair. Instances remain stateless and derive identity from the request, not the container name. They can instead serve Team1 if the Master maps those endpoints to `p1` and `p3`. Do not bake credentials or the host `.env` into the image; provide runtime environment configuration. See the README for startup and networking details.
