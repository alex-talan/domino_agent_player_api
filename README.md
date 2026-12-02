# GenAI Domino Player

A stateless FastAPI player for the Domino Master. It accepts the Master's current hand and public game state on every turn, computes legal moves locally, and uses AI-Core's agents, prompt providers, and LLM providers to choose among them.

A LangGraph `StateGraph` explicitly orchestrates the turn for pedagogical purposes. The Master remains authoritative for accepting moves and ending games.

## Team rules

- **Team0:** `p0` and `p2`. **Team1:** `p1` and `p3`. A player emptying their hand wins for both teammates.
- The Master always deals `[6|6]` (tile **27**) to `p0`. On an empty table, `p0` must play `{"tile":27,"position":"head"}`. Opening requests from another player or without tile 27 return HTTP 400 without invoking the model. A valid opening still goes through the model; repair and fallback cannot select a different opening.
- When blocked, compare **only** the remaining pip totals of the **last player to place a tile** (the blocker) and the **next player to their right** in turn order. The lower total wins for that player's team. A tie goes to the blocker's team. Do not sum teammates' hands or compare all four players.
- The model considers supporting its teammate as well as restricting opponents. No private hands, messages, or state are shared between the two APIs. The Master detects blocks, handles disqualification edge cases, and supplies the final result.

## Turn orchestration with LangGraph

The graph is compiled once when the application starts, then executed asynchronously with fresh state for every `/play` request. FastAPI validates the request before entering the graph; invalid requests never invoke an agent.

```mermaid
flowchart TD
    START([START]) --> prepare["prepare: compute legal moves and render turn context"]
    prepare --> decide["decide: AI-Core StructuredAgent"]
    decide --> validate["validate: strict schema and legal-move membership"]
    validate -->|Legal move| record["record: log decision source and metadata"]
    validate -->|Invalid output, first attempt, budget remains| repair["repair: same agent with one safe correction"]
    repair --> validate
    validate -->|Provider error, deadline, or repair exhausted| fallback["fallback: deterministic legal move"]
    fallback --> record
    record --> END([END])
```

- **AI-Core agent:** `StructuredAgent[LlmMoveDecision]` prepares role-tagged messages and delegates structured generation to the configured `LlmProvider`. Both `decide` and `repair` call this agent, not the provider directly.
- **AI-Core prompt provider:** `StaticPromptProvider` supplies the system prompt loaded from `prompts/domino-system.md`. Its f-string template syntax requires literal braces to be escaped internally; the model receives the exact original text, including JSON examples. The player template still uses only the four literal JSON-token replacements (`{{GAME_STATE_JSON}}`, `{{DECODED_CONTEXT_JSON}}`, `{{LEGAL_MOVES_JSON}}`, `{{NEXT_PLAYER_FAILS}}`), then becomes the agent's user query. This deliberately avoids interpreting game JSON as Jinja2 or f-string templates.
- **Validation and repair:** Python checks the candidate against independently enumerated legal moves. Only malformed/illegal output can enter `repair`, at most once. A repair sends the original user prompt plus an application-generated correction; it does not echo invalid output or carry conversation history from another turn.
- **Shared deadline:** preparation, graph transitions, provider retries, and repair use a single absolute turn deadline. Each generation is cancelled at that same deadline. There are no graph-level retries or extra agent loops. Deadline/provider failures route to `fallback`, then `record`. Keep deployment margin below the Master's timeout for local fallback, logging, and HTTP delivery.
- **Request isolation:** state contains the authoritative request, legal moves, prompt, candidate, attempt/retry counts, deadline, and final move/source. There is no checkpointer, persistent memory, or retained hand. `/end` bypasses the graph and never calls an agent.

## Setup

Requires Python 3.11 or newer. From the repository root:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Create a `.env` file in the repository root with the following values, or set them in the process environment before starting the API:

```text
AI_CORE_PROVIDER=openai
AI_CORE_MODEL=<provider model or deployment name>
TURN_TIMEOUT_SECONDS=7
MASTER_TIMEOUT_SECONDS=10
AI_CORE_TEMPERATURE=0
OPENAI_API_KEY=<secret from the environment or secret manager>
```

Startup automatically loads the repository-root `.env` for both `python -m domino_player` and the Uvicorn ASGI entry point. It does not search the current working directory. Existing process environment variables take precedence over `.env` values. The file is optional when the required variables are already set in the environment. Keep credentials out of Git; `.env` is ignored by this repository.

`TURN_TIMEOUT_SECONDS` is required because the Master's timeout is deployment specific. The AI-Core adapter may retry rate limits, but all attempts and one optional response repair are bounded by this total deadline.

The Master disqualifies a player whose `/play` call exceeds `Domino:PlayerTimeoutSeconds` (default **10 s**). Keep `TURN_TIMEOUT_SECONDS` at least 2 s below it (for example `7`), so the deterministic fallback can still answer in time. Set `MASTER_TIMEOUT_SECONDS` to the Master's value to make startup fail when the two settings are inconsistent. `.env.example` contains a sanitized starting configuration.

Supported `AI_CORE_PROVIDER` values and their provider-specific configuration:

| Provider | Model setting | Required credential/configuration |
|---|---|---|
| `openai` | `AI_CORE_MODEL` | `OPENAI_API_KEY` |
| `azure-openai` | Azure deployment name | `AZURE_OPENAI_ENDPOINT`, `AZURE_OPENAI_API_KEY`, `AZURE_OPENAI_API_VERSION` |
| `google` | `AI_CORE_MODEL` | `GOOGLE_API_KEY` |
| `bedrock` | Bedrock model ID | AWS SDK credentials and `AWS_REGION` or `AWS_DEFAULT_REGION` |
| `ollama` | `AI_CORE_MODEL` | Optional `OLLAMA_BASE_URL` (default `http://localhost:11434`) |
| `openrouter` | OpenRouter model ID | `OPENROUTER_API_KEY` |
| `vertex-ai` | `AI_CORE_MODEL` | ADC credentials, `GOOGLE_CLOUD_PROJECT`, `GOOGLE_CLOUD_LOCATION` |
| `offline` | any value (ignored) | None. **Test-only:** never calls a model; every turn uses the deterministic fallback and is logged with `source=fallback failure_category=OfflineProviderError`. Used by the cross-project smoke test. |

`AI_CORE_TEMPERATURE` defaults to `0` and must be between 0 and 2. Prompts are loaded from the repository's `prompts/` directory by default. Set `DOMINO_PROMPTS_DIR` to an alternate prompt directory; relative paths are resolved from the project root, not the process working directory. `APP_HOST` and `APP_PORT` configure the bind address and port (defaults: `0.0.0.0` and `8000`).

## Run one player natively

```powershell
$env:PYTHONPATH = (Resolve-Path .\ai-core).Path + ";" + (Resolve-Path .\src).Path
python -m domino_player
```

Run these commands from the repository root. `PYTHONPATH` points at the starter-kit source because AI-Core's current editable-install metadata exposes its internal package directories rather than their package roots. The requirements install the local `agents`, `prompt_providers`, `llm_providers`, and `tools` packages (`tools` is an AI-Core agent dependency; the domino agent uses no tools). The default address is `http://localhost:8000`. `APP_HOST` and `APP_PORT` are passed through to Uvicorn. Startup fails if the selected provider configuration or either prompt file is missing or invalid.

## Run two teammates with containers

Requires Docker with Linux containers and Docker Compose v2. Create the repository-root `.env` using the provider settings above; it is passed to the containers at runtime, never copied into the image. Then, from the repository root:

```powershell
docker compose config --quiet
docker compose up --build -d
docker compose ps
curl.exe --fail http://localhost:8000/openapi.json
curl.exe --fail http://localhost:8002/openapi.json
```

The two services use the same image, AI-Core integration, prompts, and `python -m domino_player` entry point:

| Master identity | Service | Address for a Master running on the host |
|---|---|---|
| `p0` (Team0) | `player-p0` | `http://localhost:8000` |
| `p2` (Team0) | `player-p2` | `http://localhost:8002` |

Configure these two addresses in the Master and provide its other two addresses for Team1 separately. No Master or opposing team is started by this Compose file. Service names are routing conventions, not identity locks: each request's `to_play` determines identity and team. To run Team1 instead, map these two addresses to `p1` and `p3` in the Master (the service names stay unchanged). Do not assign the two endpoints to opposite teams if they are intended to be a pair.

Each container binds `0.0.0.0:8000`; Compose overrides `APP_HOST`, `APP_PORT`, and `DOMINO_PROMPTS_DIR` from the host `.env` so host-specific paths or port settings do not break container startup. Prompts are included in the image; rebuild after editing them. The health check fetches the OpenAPI schema and spends no model tokens; it does not prove that the configured provider can generate responses.

If the Master joins the Compose network, use `http://player-p0:8000` and `http://player-p2:8000`. A Master in a separate container cannot use its own `localhost` to reach these services: join the shared network or use the published host ports via an appropriate host address. Similarly, a local Ollama server must be reachable from inside each player container: on Docker Desktop set `OLLAMA_BASE_URL=http://host.docker.internal:11434`, not `localhost`. AWS/Vertex credentials that depend on local files require read-only runtime mounts and container-appropriate paths; the image does not copy host credential files.

Inspect logs or stop the pair with:

```powershell
docker compose logs --tail 100 player-p0 player-p2
docker compose down
```

Both instances are stateless and can run concurrently. No teammate-to-teammate channel or persistent shared hand is introduced. Use a provider/model with sufficient capacity for both instances, and keep `TURN_TIMEOUT_SECONDS` below the Master's timeout.

## Master callbacks

`POST /play` accepts the exact Master fields, including the optional diagnostic `game_id` (UUID) and `turn` (positive integer) that the Master always sends, and rejects any other property. `game_id` and `turn` are logged in the `domino_decision` line but are never rendered into the prompts.
Example:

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
  "your_tiles": [0, 3, 27, 6, 12, 17, 21]
}
```

For this opening, the response is exactly `{"tile": 27, "position": "head"}`. Later responses also contain only `tile` and `position`; when no tile is legal the result is `{"tile": -1, "position": ""}`. The model chooses team strategy among locally computed legal moves. Invalid model output gets at most one repair request. Provider errors, invalid repaired output, and deadline expiry use the deterministic fallback: highest tile points, then lowest identifier, then head before tail. The fallback source and sanitized failure category are logged. Null histories remain supported for disqualified players; they do not change team membership.

### Strategy summary logging

The model must return `{"tile": <int>, "position": "head"|"tail"|"", "reasoning": "<text>"}`. `reasoning` is a concise strategy summary with relevant team considerations, not detailed internal deliberation. Missing, blank or overlong reasoning, or extra keys, trigger the single repair. For accepted LLM moves the `record` node logs it to stdout as plain text (the existing log label is retained):

```text
2025-01-01 12:00:00,000 INFO domino_player.decision: Chain of thought (request 1f3c…, player p1, tile 4 at tail):
I expose a number the next opponent previously failed to match while keeping an end playable.
```

Fallback moves log no reasoning. The summary is never returned to the Master (the `/play` response model is `{tile, position}` only) and is not persisted by the application. Container stdout follows Docker's logging configuration; apply your deployment's retention policy.

`POST /end` accepts `{"win": true}` or `{"win": false}` for the supplied team outcome, plus the optional `your_tiles` (final hand, 0–7 unique identifiers), `game_id`, `turn`, `player` (`p0`–`p3`), `reason` (`domino`, `blocked`, `forfeit`, `no_contest`) and `winning_team` (`Team0`, `Team1` or null) sent by the Master. Invalid values return HTTP 400. It logs the result and returns HTTP 200 with an empty body. It does not call the model or affect later turns. The player does not infer a result or correlate notifications across games; `game_id` is logged for diagnostics only.

Prompts can be customized in `prompts/domino-system.md` and `prompts/domino-player.md`. Keep the four literal JSON placeholders in the player prompt exactly once each.

`{{NEXT_PLAYER_FAILS}}` is filled by `compute_next_player_fails` in `src/domino_player/rules.py`: the sorted numbers the next active player is known not to hold, deduced from their passes (each pass on a nonempty table means they held neither exposed end). Histories are replayed round by round in p0–p3 order, over every possible tile placement; only numbers proven on all branches consistent with the current `head`/`tail` are kept. Example: p1 to play, `p2: [-1]` passed on ends 4/3 → `[3, 4]`, so playing `(0,4)` on tail 0 exposes a 4 that p2 cannot answer.

The decoded context also includes `team_context`: `team`, `teammate`, `opponents`, `next_player`, `next_player_is_teammate`, and `block_comparison_player`. `block_comparison_player` is the fixed next seat whose pips the Master compares if this player blocks the table, even when that seat is disqualified. The last flag prevents blindly treating a forced pass as advantageous when disqualifications make the next active player a teammate. No extra fields are added to the Master's request or response.

## Checks

```powershell
python -m pytest
```

Tests use a mocked AI-Core provider and do not make live model calls. The AI-Core adapter exposes context-local retry counts. Token usage is not exposed by its structured-output port, so application decision logs mark it unavailable. The real AI-Core `StructuredAgent`, `StaticPromptProvider`, and compiled LangGraph run in application tests; only provider output is mocked. Tests exercise the success/repair/fallback node sequences, a shared deadline across repair, concurrent-turn isolation, and retry-count propagation. A topology test checks that the Mermaid edges above match the compiled graph.

Team regressions cover all four identity mappings, a teammate becoming the next active player, invalid opening requests, and forced double-six moves through LLM success, repair and fallback. Block scoring is documented in both runtime prompts; it is adjudicated by the Master, not calculated by this API.

To run regression tests for the reused AI-Core components:

```powershell
python -m pytest ai-core\agents\tests\test_agents.py ai-core\prompt_providers\tests\test_prompt_providers.py ai-core\llm_providers\tests\test_llm_providers.py -q
```
