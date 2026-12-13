# Coding standards

What a reviewer checks in a diff, beyond what the tests already enforce. Each rule is a judgement call; where to find things is in `docs/agents/`.

## Game rules

- The backend is the authority on every rule: a rule the frontend enforces (a disabled button, a hidden option) is also refused by the endpoint with a 400. A rule checked only in the UI is a finding.
- A rule shown in both places (max cards, the forbidden bid, tricks adding up) uses the same formula in `GamePage.jsx`'s helpers and the router. A change to one side without the other is a finding.
- A score comes from `_calculate_score` and is stored on `TrickResult` when results are submitted. A second copy of the formula, or a score recomputed at query time (in stats, the scoreboard or the frontend), is a finding. A formula change comes with a script like `scripts/recompute_scores.py` for the stored rows.
- A change that applies to one variant checks `game.variant`; one that silently changes Pirat Bridge while fixing Møgspar (or the other way round) is a finding. Both variants get a test.

## The API

- Every new endpoint takes `Depends(get_current_user)`, unless it is deliberately public like `/auth/login`. GM-only actions check `game.game_master_id` and answer 403; state checks (lobby, active, round phase) answer 400 before anything is written.
- Bids, results and seats belong to the `Player`, not the `User`: unregistered Players have no User. Code that reaches `user_id` to find someone's bid or score is a finding.
- A new column on an existing table has its `ALTER TABLE` line in `_MIGRATIONS` (`docs/agents/backend.md`, Schema changes); the lines already there are never edited.
- Settings and secrets come from `config.py` and the environment. A hard-coded secret, origin or path is a finding.
- Stats figures come from `_compute_stats_for_games`. A new metric is added there, not computed in a separate query.

## The frontend

- Network calls go through `src/api.js`. A `fetch` anywhere else is a finding.
- A view refreshes with `refresh()` after a change; it doesn't patch local copies of the game or round state.
- Colours are the CSS variables in `index.css` (teal accent, amber for GM and warnings, red for errors), so dark mode keeps working. A hard-coded colour in a component is a finding.
- New screens and states follow `docs/mogspar-mockups.html` and the class names in `index.css`.

## Tests and words

- A behaviour change comes with a test through the API (`docs/agents/testing.md`); a test that reaches into the ORM or a router function instead of the HTTP API is a finding.
- Names use the game's words as the code does: game master (GM), Player, seat, dealer, round, bid, forbidden bid, tricks, score, variant, lobby. A synonym (e.g. "host", "guess", "points") for one of these is a finding.
