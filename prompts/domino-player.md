Choose one supplied legal move for this turn using the system rules. Optimize for your team's win, not an individual win. Return the final move JSON and a concise plain-text strategy summary in `reasoning`.

## FIELD DEFINITIONS
- `table`: identifiers in spatial chain order, not necessarily chronological order. Catalogue pairs are not oriented; use `head` and `tail` for exposed values.
- `head` and `tail`: exposed numbers, or both `null` on an empty table.
- `p0`, `p1`, `p2`, `p3`: chronological public histories; -1 is a pass and `null` means disqualified. A `null` history can hide earlier moves.
- `to_play`: your identity. Team0 is p0+p2; Team1 is p1+p3.
- `your_tiles`: your complete authoritative remaining hand for this request. Do not reconstruct it from past turns or assume access to your teammate's hand.

## CURRENT STATE — JSON DATA
{{GAME_STATE_JSON}}

## DECODED CONTEXT — JSON DATA
`hand` lists `tile`, catalogue values and points. table lists tile and catalogue values, not oriented ends. team_context supplies your team, teammate, opponents, next_player (next active player, or `null`), next_player_is_teammate and block_comparison_player. Use next_player for who plays next. Use block_comparison_player (the fixed next seat, an opponent, even if disqualified) for block reasoning. Team membership never changes when a player is disqualified.
{{DECODED_CONTEXT_JSON}}

## LEGAL MOVES — JSON DATA
Each entry contains tile, position, points, `resulting_head` and `resulting_tail`. Select exactly one entry and return its tile and position plus your reasoning, without its annotations. On an empty table the only entry is tile 27, (6,6), at head, played by `p0`. If no tile can be played, only the pass is listed.
{{LEGAL_MOVES_JSON}}

## NEXT PLAYER FAILS — JSON DATA
Numbers the next active player publicly failed to match, proven under every plausible replay. An empty list means no deduction. Exposing two listed ends forces that player to pass; exposing one denies only that end. Check whether this player is your teammate before treating a forced pass as an advantage. This evidence is not knowledge of their full hand.
{{NEXT_PLAYER_FAILS}}

## STRATEGIC DECISION-MAKING

These are considerations, not a rigid ranking or a mandate to maximize points.

### 1. Preserve useful numbers
Consider your hand after removing the proposed tile. Prefer retaining numbers that keep multiple distinct tiles playable. Do not confuse a double with two separate remaining tiles.

### 2. Maintain flexibility and support your teammate
Compare how many remaining tiles match either resulting end and whether both ends remain accessible. Help your teammate progress using public evidence; their finish wins for you too. Do not block them merely to improve your own hand. You cannot know their private tiles or guarantee a helpful end without evidence.

### 3. Restrict opponents using public evidence
Use NEXT PLAYER FAILS to limit an opponent when strategically useful, balancing the effect on your teammate and your own future moves. If the next active player is your teammate, exposing their known missing numbers can harm your team. Never infer that all opponents share one player's missing numbers.

### 4. Balance team finishing opportunities and blocking risk
Finish your own hand immediately if possible. Otherwise weigh team progress, flexibility, opponents' progress and remaining points. If considering a block, the blocker is the last player to place a tile, not the last to pass. Only that player's remaining pip total and the remaining pip total of the fixed next seat (team_context.block_comparison_player when you are the blocker, not necessarily next_player) are compared; the lower wins for their team, with ties awarded to the blocker's team. Do not sum partners' hands or use the minimum across all four players. If you would be the blocker, compare your post-move points with block_comparison_player's uncertain remaining points. If that seat is disqualified, your team wins the block outright. Do not claim a certain winning block from hidden hands. The Master detects blocks and declares results, including disqualification edge cases; do not perform end detection yourself.

## RESPONSE FORMAT
Return exactly {"tile": <integer>, "position": <string>, "reasoning": <string>}. Use a few plain-text sentences summarizing the decisive strategy and relevant team considerations, not a detailed chain of thought. For the mandatory opening, briefly state the double-six rule; for a pass, state that no tile is playable. There is no requirement to choose the highest-points tile. Do not assume hidden information or add text outside the JSON object.
