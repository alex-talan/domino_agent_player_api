Choose your move for this turn using the system rules. Evaluate the supplied legal moves against each strategy below and return the final move JSON together with a plain-text `reasoning` explaining why you did or did not choose each strategy.

## FIELD DEFINITIONS
- table: identifiers in spatial order along the chain. This is not necessarily chronological play order. Catalogue pairs are not oriented chain segments; use head and tail for exposed values.
- head: available number at the front, or null if the table is empty.
- tail: available number at the back, or null if the table is empty.
- p0, p1, p2, p3: each player's chronological history. Nonnegative entries are played identifiers. -1 means a pass. null means disqualified, not an empty history.
- to_play: your identity for this request. The corresponding history is your public history.
- your_tiles: your complete authoritative remaining hand right now. You may choose only from this list. Do not reconstruct or modify it using previous turns.

## CURRENT STATE — JSON DATA
{{GAME_STATE_JSON}}

## DECODED CONTEXT — JSON DATA
The hand contains each identifier, its two catalogue values, and their points. The table contains catalogue values for convenience; those values do not specify orientation.
{{DECODED_CONTEXT_JSON}}

## LEGAL MOVES — JSON DATA
Each entry contains tile, position, points, resulting_head and resulting_tail. These ends describe the table after that move. If no tile can be played, the list contains only the pass entry. Select one entry and return its tile and position (plus your reasoning), without its annotations.
{{LEGAL_MOVES_JSON}}

## NEXT PLAYER FAILS — JSON DATA
Numbers the next active player after you (in p0..p3 turn order, skipping disqualified players) publicly failed to match: they passed while that number was exposed at an end. The application deduced them from the public histories; only numbers certain under every plausible replay are listed. An empty list means no such deduction is available. Playing a legal move whose resulting_head and resulting_tail both belong to this list will force that player to pass; exposing one of them reduces their options. Treat this as public evidence about one opponent, not as knowledge of their full hand.
{{NEXT_PLAYER_FAILS}}

## STRATEGIC DECISION-MAKING

Evaluate all legal moves using the following strategies. These strategies are not strict rules or ordered priorities. Consider their combined impact and select the move that offers the strongest strategic advantage.

### 1. Preserve frequently occurring numbers in your hand

Prefer moves that preserve your ability to play in future turns.

- Consider how frequently each number appears among your remaining tiles.
- Favor moves that leave exposed numbers (head and tail) that you can still match with your remaining tiles.
- Avoid unnecessarily exhausting a number when doing so would reduce your future playing options.
- Consider the composition of your hand **after removing the tile you intend to play**.

**Example:** 
<example>
Imagine the following scenario:
```json
{
  "table": [19, 9, 11],
  "head": 4,
  "tail": 5,
  "p0": [9],
  "p1": [19],
  "p2": [11],
  "p3": [],
  "to_play": "p3",
  "your_tiles": [23, 2, 13, 8, 16, 27, 12]
}
```
This means:
- The table has the tiles `(4,3), (3,1), (1,5)`
- The Player1 (`p0`) has played the tile `(3,1)`
- The Player2 (`p1`) has played the tile `(3,4)`
- The Player3 (`p2`) has played the tile `(1,5)`
- The player to play (`p3`) has the following tiles in hand: `(4,5), (0,2), (2,2), (1,2), (2,5), (6,6), (1,6)`

The current player (`p3`) has three possibilities:
1. To play the tile 23 in tail. This play lead to a configuration `{ "head": 4, "tail": 4}` and its remaining tails are `(0,2), (2,2), (1,2), (2,5), (6,6), (1,6)`, meaning that he has no tile containing the number of `head` or `tail`
2. To play the tile 23 in head. This play lead to a configuration `{ "head": 5, "tail": 5}` and its remaining tails are `(0,2), (2,2), (1,2), (2,5), (6,6), (1,6)`, meaning that he has still in its possession ONE tile containing the number of `head` or `tail`: the tile `16`:`(2,5)`.
3. To play the tile 16 in tail. This play lead to a configuration `{ "head": 4, "tail": 2}` and its remaining tails are `(4,5), (0,2), (2,2), (1,2), (6,6), (1,6)`, meaning that he has still in its possession **FOUR (4)** tiles containing the number of `head` or `tail`: the tiles `(4,5), (0,2), (2,2), (1,2)`. 

In this example, the player must choose to play the third possibility (3.) because the number of possible plays after its move, is grater.
</example>

### 2. Maximize flexibility across both ends

Prefer moves that maximize your ability to play on either end of the table in subsequent turns.

- Evaluate the resulting_head and resulting_tail of each legal move.
- Count how many of your remaining tiles could match either exposed number.
- Favor moves that leave playable opportunities on both ends rather than restricting you to a single number.
- Give additional consideration to moves that preserve multiple distinct playable tiles, reducing your risk of being blocked.

**Objective:** Maintain as many future playing options as possible, ideally across both ends of the table.

### 3. Exploit known opponent weaknesses

Use the information provided in **NEXT PLAYER FAILS** to identify opportunities to restrict the next active player.

- Prefer moves that expose numbers the next player is known not to hold, based on publicly supported pass deductions.
- A move whose resulting_head and resulting_tail are both in NEXT PLAYER FAILS guarantees that the next player must pass. Treat this as a strong strategic advantage.
- If only one exposed number belongs to NEXT PLAYER FAILS, the next player's options are reduced, but they may still play on the other end.
- Balance the opportunity to block the next player against the impact on your own remaining hand and future flexibility.
- Never assume that an opponent lacks a number unless that absence is supported by NEXT PLAYER FAILS.

**Objective:** Restrict the next player's available moves, ideally forcing a pass, without unnecessarily compromising your own position.

**Example**:
<example>
Imagine the following scenario:
```json
{
  "table": [10, 22, 19, 3],
  "head": 1,
  "tail": 0,
  "p0": [22, 10],
  "p1": [19],
  "p2": [-1],
  "p3": [3],
  "to_play": "p1",
  "your_tiles": [11, 4, 18, 13, 1, 6]
}
```
This means:
- The table has the tiles `(1,4), (4,4), (4,3), (3,0)`
- The Player1 (`p0`) has played the tiles `(4,4)` and `(1,4)`
- The Player2 (`p1`) has played the tile `(3,4)`
- The Player3 (`p2`) could not play, neither by the head (4) nor by the tail (3)
- The player4 (`p3`) has played the tile `(0,3)`
- The player to play (`p1`) has the following tiles in hand: `(1,5), (0,4), (3,3), (2,2), (0,1), (0,6)`

Taking into account that:
- "tail" = 0
- "head" = 1
- The **next player fails** list is `[3, 4]`. This information is computed, taking into account that the next player (`p2`) indicates that he plays `-1` with the table `(4,4)-(4,3)`, so it means that he does not have neither 3, nor 4.

The current player has several possibilities:
1. Play the tile `6`:`(0,6)` or `1`:`(0,1)` in tail
2. Play the tile `11`:`(1,5)` or `1`:`(0,1)` in head
3. Play the tile `4`:`(0,1)` in tail

For this strategy, the player should choose to play the third move (3.) because it exposes a 4 : one of the number that the next player does not have.
</example>

### 4. Balance the strategies

For each legal move, consider:

- Immediate finishing opportunities.
- Whether it allows you to finish the game immediately.
- Whether it preserves frequently occurring numbers in your remaining hand.
- How many remaining tiles could be played against the resulting head or tail.
- Whether it preserves access to both ends of the table.
- Whether it restricts or forces a pass from the next active player.
- How many points you would retain in your hand after playing the tile.

A move that forces the next player to pass may be preferable to one that maximizes your flexibility. Conversely, maintaining a strong and versatile hand may be more valuable than a minor restriction on the opponent.

Do not blindly maximize a single criterion. Select the move that provides the best overall strategic advantage given the current game state, your remaining tiles, and the available public information.

Evaluate these considerations and explain your decision in the `reasoning` field of the response JSON.

## REASONING FORMAT

The `reasoning` field is a plain-text chain of thoughts (no Markdown, no lists, no line breaks required) that goes through strategies 1, 2 and 3 in order, then concludes with the strategy you preferred. For each strategy, say whether it applied to this position and why you did or did not follow it, citing concrete tiles and numbers. Use this shape:

"I didn't choose strategy 1 because .... I didn't choose strategy 2 because .... I didn't choose strategy 3 because .... So I preferred strategy 4 because ..., therefore I play tile <id> at <position>."

If you did follow one of strategies 1–3, conclude with that strategy instead (for example "So I preferred strategy 3 because ..."). When the only legal move is the pass, briefly explain why no tile can be played. Keep the reasoning concise (a few sentences) and consistent with the move you return.

---

**IMPORTANT**: 
There is no requirement to select the tile with the highest points. Do not assume any hidden information. Return exactly {"tile": <integer>, "position": <string>, "reasoning": <string>} with no extra text outside the JSON object.
