"""Statistics tests — leaderboard and personal stats endpoints."""

from conftest import client, register_and_login  # noqa: F401


def _finished_game(client, alice_bid=1, bob_bid=1):
    """
    Create a finished 2-player game with one scored round.
    cards=3, alice_bid=1, bob_bid=1 (2≠3 — safe with last-bidder constraint).
    alice wins 1 (hit, 11); bob wins 2 (miss, −1).
    Returns (code, alice_headers, bob_headers).
    """
    alice = register_and_login(client, "alice", "alice@example.com")
    bob   = register_and_login(client, "bob",   "bob@example.com")
    code  = client.post("/games", headers=alice).json()["code"]
    client.post(f"/games/{code}/join", headers=bob)
    client.post(f"/games/{code}/start", headers=alice)
    client.post(f"/games/{code}/rounds", json={"cards_per_player": 3}, headers=alice)
    client.post(f"/games/{code}/rounds/1/bid", json={"bid": alice_bid}, headers=alice)
    client.post(f"/games/{code}/rounds/1/bid", json={"bid": bob_bid}, headers=bob)
    client.post(f"/games/{code}/rounds/1/results", headers=alice, json={
        "results": [
            {"username": "alice", "tricks_won": 1},
            {"username": "bob",   "tricks_won": 2},
        ]
    })
    client.post(f"/games/{code}/finish", headers=alice)
    return code, alice, bob


# ---------------------------------------------------------------------------
# Leaderboard
# ---------------------------------------------------------------------------

def test_leaderboard_returns_200(client):
    _finished_game(client)
    alice = register_and_login(client, "alice", "alice@example.com")
    assert client.get("/stats/leaderboard", headers=alice).status_code == 200


def test_leaderboard_shape(client):
    _finished_game(client)
    alice = register_and_login(client, "alice", "alice@example.com")
    entries = client.get("/stats/leaderboard", headers=alice).json()
    assert isinstance(entries, list)
    entry = entries[0]
    for field in ("username", "is_registered", "games_played", "games_won",
                  "total_score", "rounds_played", "bid_accuracy"):
        assert field in entry


def test_leaderboard_sorted_by_avg_per_round(client):
    """Primary sort is avg_score_per_round desc; -1 sentinels sink to bottom."""
    _finished_game(client)
    alice = register_and_login(client, "alice", "alice@example.com")
    entries = client.get("/stats/leaderboard", headers=alice).json()
    keys = [e["avg_score_per_round"] if e["avg_score_per_round"] != -1 else float("-inf")
            for e in entries]
    assert keys == sorted(keys, reverse=True)


def test_leaderboard_contains_players(client):
    _finished_game(client)
    alice = register_and_login(client, "alice", "alice@example.com")
    entries = client.get("/stats/leaderboard", headers=alice).json()
    usernames = {e["username"] for e in entries}
    assert {"alice", "bob"} == usernames


def test_leaderboard_empty_before_any_games(client):
    alice = register_and_login(client, "alice", "alice@example.com")
    entries = client.get("/stats/leaderboard", headers=alice).json()
    assert entries == []


def test_leaderboard_requires_auth(client):
    assert client.get("/stats/leaderboard").status_code == 401


def test_leaderboard_variant_filter(client):
    """Pirat Bridge games are excluded when filtering by mogspar."""
    alice = register_and_login(client, "alice", "alice@example.com")
    bob   = register_and_login(client, "bob",   "bob@example.com")
    code  = client.post("/games", headers=alice).json()["code"]
    client.post(f"/games/{code}/join", headers=bob)
    client.post(f"/games/{code}/variant", json={"variant": "pirat_bridge"}, headers=alice)
    client.post(f"/games/{code}/start", headers=alice)
    client.post(f"/games/{code}/rounds", json={"cards_per_player": 3}, headers=alice)
    client.post(f"/games/{code}/rounds/1/bid", json={"bid": 1}, headers=alice)
    client.post(f"/games/{code}/rounds/1/bid", json={"bid": 1}, headers=bob)
    client.post(f"/games/{code}/rounds/1/results", headers=alice, json={
        "results": [
            {"username": "alice", "tricks_won": 1},
            {"username": "bob",   "tricks_won": 2},
        ]
    })
    client.post(f"/games/{code}/finish", headers=alice)

    # Filtering by mogspar should return no entries (only pirat_bridge game exists)
    entries = client.get("/stats/leaderboard?variant=mogspar", headers=alice).json()
    assert entries == []

    # Filtering by pirat_bridge should return the players
    entries_pb = client.get("/stats/leaderboard?variant=pirat_bridge", headers=alice).json()
    usernames = {e["username"] for e in entries_pb}
    assert {"alice", "bob"} == usernames


# ---------------------------------------------------------------------------
# Personal stats (/stats/me)
# ---------------------------------------------------------------------------

def test_me_returns_200(client):
    _, alice, _ = _finished_game(client)
    assert client.get("/stats/me", headers=alice).status_code == 200


def test_me_shape(client):
    _, alice, _ = _finished_game(client)
    body = client.get("/stats/me", headers=alice).json()
    for field in ("username", "games_played", "games_won", "total_score",
                  "rounds_played", "bid_accuracy", "recent_games"):
        assert field in body


def test_me_correct_stats(client):
    # alice hits (11), bob misses (-1). alice wins the game.
    _, alice, _ = _finished_game(client)
    body = client.get("/stats/me", headers=alice).json()
    assert body["username"] == "alice"
    assert body["games_played"] == 1
    assert body["games_won"] == 1
    assert body["total_score"] == 11
    assert body["rounds_played"] == 1
    assert body["bid_accuracy"] == 1.0   # 1 bid, hit


def test_me_recent_games_not_empty(client):
    _, alice, _ = _finished_game(client)
    body = client.get("/stats/me", headers=alice).json()
    assert len(body["recent_games"]) >= 1
    game = body["recent_games"][0]
    for field in ("code", "created_at", "status", "num_players",
                  "rounds_played", "your_score", "rank"):
        assert field in game


def test_me_no_games(client):
    alice = register_and_login(client, "alice", "alice@example.com")
    body = client.get("/stats/me", headers=alice).json()
    assert body["games_played"] == 0
    assert body["total_score"] == 0
    assert body["recent_games"] == []


def test_me_requires_auth(client):
    assert client.get("/stats/me").status_code == 401


def test_me_variant_filter(client):
    """Personal stats variant filter only counts matching games."""
    alice = register_and_login(client, "alice", "alice@example.com")
    bob   = register_and_login(client, "bob",   "bob@example.com")

    # Create one pirat_bridge finished game
    code = client.post("/games", headers=alice).json()["code"]
    client.post(f"/games/{code}/join", headers=bob)
    client.post(f"/games/{code}/variant", json={"variant": "pirat_bridge"}, headers=alice)
    client.post(f"/games/{code}/start", headers=alice)
    client.post(f"/games/{code}/rounds", json={"cards_per_player": 3}, headers=alice)
    client.post(f"/games/{code}/rounds/1/bid", json={"bid": 1}, headers=alice)
    client.post(f"/games/{code}/rounds/1/bid", json={"bid": 1}, headers=bob)
    client.post(f"/games/{code}/rounds/1/results", headers=alice, json={
        "results": [
            {"username": "alice", "tricks_won": 1},
            {"username": "bob",   "tricks_won": 2},
        ]
    })
    client.post(f"/games/{code}/finish", headers=alice)

    body_mogspar = client.get("/stats/me?variant=mogspar", headers=alice).json()
    assert body_mogspar["games_played"] == 0

    body_pb = client.get("/stats/me?variant=pirat_bridge", headers=alice).json()
    assert body_pb["games_played"] == 1


# ---------------------------------------------------------------------------
# Scoped stats (/stats/scoped)
# ---------------------------------------------------------------------------

def _finish_game(client, gm_headers, participants):
    """
    Build and finish a game. `participants` is a list of (username, headers)
    tuples where the first entry is the game master. Uses cards=5 so bids of 1
    each and tricks distributed as (5-(n-1), 1, 1, ...) is always safe.
    """
    n = len(participants)
    cards = 5
    code = client.post("/games", headers=gm_headers).json()["code"]
    for _, h in participants[1:]:
        client.post(f"/games/{code}/join", headers=h)
    client.post(f"/games/{code}/start", headers=gm_headers)
    client.post(f"/games/{code}/rounds", json={"cards_per_player": cards}, headers=gm_headers)
    for _, h in participants:
        client.post(f"/games/{code}/rounds/1/bid", json={"bid": 1}, headers=h)
    results = [
        {"username": u, "tricks_won": (cards - (n - 1)) if i == 0 else 1}
        for i, (u, _) in enumerate(participants)
    ]
    client.post(f"/games/{code}/rounds/1/results", headers=gm_headers, json={"results": results})
    client.post(f"/games/{code}/finish", headers=gm_headers)
    return code


def test_scoped_all(client):
    _finished_game(client)
    alice = register_and_login(client, "alice", "alice@example.com")
    body = client.get("/stats/scoped?scope=all", headers=alice).json()
    assert body["scope"] == "all"
    assert body["games_count"] == 1
    assert {p["username"] for p in body["players"]} == {"alice", "bob"}


def test_scoped_players_exact_match(client):
    # Game 1: alice + bob
    _finished_game(client)
    # Game 2: alice + bob + carol
    alice = register_and_login(client, "alice", "alice@example.com")
    bob   = register_and_login(client, "bob",   "bob@example.com")
    carol = register_and_login(client, "carol", "carol@example.com")
    _finish_game(client, alice, [("alice", alice), ("bob", bob), ("carol", carol)])

    body = client.get(
        "/stats/scoped?scope=players&match=exact&players=alice,bob", headers=alice
    ).json()
    assert body["games_count"] == 1
    assert {p["username"] for p in body["players"]} == {"alice", "bob"}


def test_scoped_players_superset_match(client):
    _finished_game(client)
    alice = register_and_login(client, "alice", "alice@example.com")
    bob   = register_and_login(client, "bob",   "bob@example.com")
    carol = register_and_login(client, "carol", "carol@example.com")
    _finish_game(client, alice, [("alice", alice), ("bob", bob), ("carol", carol)])

    body = client.get(
        "/stats/scoped?scope=players&match=superset&players=alice,bob", headers=alice
    ).json()
    assert body["games_count"] == 2
    assert {p["username"] for p in body["players"]} == {"alice", "bob", "carol"}


def test_scoped_players_requires_players_param(client):
    alice = register_and_login(client, "alice", "alice@example.com")
    r = client.get("/stats/scoped?scope=players&match=exact", headers=alice)
    assert r.status_code == 400


def test_scoped_game(client):
    code, alice, _ = _finished_game(client)
    body = client.get(f"/stats/scoped?scope=game&game_code={code}", headers=alice).json()
    assert body["games_count"] == 1
    assert body["game_code"] == code


def test_scoped_game_requires_membership(client):
    code, _, _ = _finished_game(client)
    carol = register_and_login(client, "carol", "carol@example.com")
    r = client.get(f"/stats/scoped?scope=game&game_code={code}", headers=carol)
    assert r.status_code == 403


def test_scoped_game_unknown_code(client):
    alice = register_and_login(client, "alice", "alice@example.com")
    r = client.get("/stats/scoped?scope=game&game_code=NOPE", headers=alice)
    assert r.status_code == 404


def test_scoped_requires_auth(client):
    assert client.get("/stats/scoped?scope=all").status_code == 401


# ---------------------------------------------------------------------------
# Lineups (/stats/lineups)
# ---------------------------------------------------------------------------

def test_lineups_surfaces_after_min_games(client):
    # Play the same alice+bob lineup twice
    _finished_game(client)
    alice = register_and_login(client, "alice", "alice@example.com")
    bob   = register_and_login(client, "bob",   "bob@example.com")
    _finish_game(client, alice, [("alice", alice), ("bob", bob)])

    body = client.get("/stats/lineups", headers=alice).json()
    assert len(body) == 1
    assert body[0]["players"] == ["alice", "bob"]
    assert body[0]["games_count"] == 2


def test_lineups_min_games_filter(client):
    _finished_game(client)  # alice+bob only once
    alice = register_and_login(client, "alice", "alice@example.com")
    body = client.get("/stats/lineups?min_games=2", headers=alice).json()
    assert body == []

    body_1 = client.get("/stats/lineups?min_games=1", headers=alice).json()
    assert len(body_1) == 1


def test_lineups_requires_auth(client):
    assert client.get("/stats/lineups").status_code == 401


def test_lineups_empty_when_no_games(client):
    alice = register_and_login(client, "alice", "alice@example.com")
    assert client.get("/stats/lineups", headers=alice).json() == []


# ---------------------------------------------------------------------------
# New metrics (avg score, position, streaks, best/worst round)
# ---------------------------------------------------------------------------

def test_leaderboard_new_metric_fields_present(client):
    _finished_game(client)
    alice = register_and_login(client, "alice", "alice@example.com")
    entries = client.get("/stats/leaderboard", headers=alice).json()
    e = entries[0]
    for field in ("win_rate", "avg_score_per_round", "avg_score_per_game",
                  "avg_position", "best_round_score", "worst_round_score",
                  "longest_hit_streak"):
        assert field in e


def test_avg_score_and_position_single_round(client):
    """alice hits (+11), bob misses (-1). alice 1st, bob 2nd."""
    _finished_game(client)
    alice = register_and_login(client, "alice", "alice@example.com")
    entries = client.get("/stats/leaderboard", headers=alice).json()
    by_user = {e["username"]: e for e in entries}
    assert by_user["alice"]["avg_score_per_round"] == 11.0
    assert by_user["alice"]["avg_score_per_game"] == 11.0
    assert by_user["alice"]["avg_position"] == 1.0
    assert by_user["alice"]["win_rate"] == 1.0
    assert by_user["alice"]["best_round_score"] == 11
    assert by_user["alice"]["worst_round_score"] == 11
    assert by_user["alice"]["longest_hit_streak"] == 1

    assert by_user["bob"]["avg_position"] == 2.0
    assert by_user["bob"]["win_rate"] == 0.0
    assert by_user["bob"]["longest_hit_streak"] == 0


def test_tied_winners_get_fractional_position_and_shared_win(client):
    """Both players tie: each gets games_won=1, avg_position=1.5."""
    # alice bids 1 hits 1 → +11. bob bids 2 hits 2 → +12. Cards=3 so 1+2=3 forbidden
    # for last bidder. So use bids=(1,1) and tricks=(1,2): alice=+11, bob=-1.
    # That's not a tie. To tie, we need equal scores. alice bid=1 tricks=1 → 11;
    # bob bid=2 forbidden (last=3-1=2). Different approach:
    # cards=4, alice bids 1 hits 1 → +11; bob bids 1 tricks 3 → miss |1-3|=-2.
    # Still not tied.
    # Simplest tie: both bid 1 and both hit 1 tricks; cards=3 → tricks sum 2 ≠ 3, invalid.
    # Use 3 players? Skip: build a custom finished game where they both get same score.
    alice = register_and_login(client, "alice", "alice@example.com")
    bob   = register_and_login(client, "bob",   "bob@example.com")
    code  = client.post("/games", headers=alice).json()["code"]
    client.post(f"/games/{code}/join", headers=bob)
    client.post(f"/games/{code}/start", headers=alice)
    # Round 1, cards=3: both bid 1 (last bidder forbidden=2, OK). Tricks 1+2=3.
    # alice hits=+11, bob misses=-1. Not tied.
    # Add a round 2 cards=3 with swapped tricks → bob hits +11, alice misses -1.
    # Then totals are both 10. But wait, round 2 first_player rotates — does that
    # affect bid order? The GM endpoint accepts explicit bids per player via
    # /rounds/{n}/bid, order-checked. We just need both players to bid.
    client.post(f"/games/{code}/rounds", json={"cards_per_player": 3}, headers=alice)
    client.post(f"/games/{code}/rounds/1/bid", json={"bid": 1}, headers=alice)
    client.post(f"/games/{code}/rounds/1/bid", json={"bid": 1}, headers=bob)
    client.post(f"/games/{code}/rounds/1/results", headers=alice, json={
        "results": [{"username": "alice", "tricks_won": 1},
                    {"username": "bob",   "tricks_won": 2}],
    })
    client.post(f"/games/{code}/rounds", json={"cards_per_player": 3}, headers=alice)
    # Bid order may rotate — post via GM endpoint which takes username explicitly.
    # Actually /rounds/{n}/bid uses the player's own token; rounds router validates
    # seat order. Safer: use /gm-bid if available. The /gm-bid endpoint accepts
    # {username, bid} from the GM. Use it to bypass seat-order issues in tests.
    client.post(f"/games/{code}/rounds/2/gm-bid", json={"username": "bob", "bid": 1}, headers=alice)
    client.post(f"/games/{code}/rounds/2/gm-bid", json={"username": "alice", "bid": 1}, headers=alice)
    client.post(f"/games/{code}/rounds/2/results", headers=alice, json={
        "results": [{"username": "alice", "tricks_won": 2},
                    {"username": "bob",   "tricks_won": 1}],
    })
    client.post(f"/games/{code}/finish", headers=alice)

    entries = client.get("/stats/leaderboard", headers=alice).json()
    by_user = {e["username"]: e for e in entries}
    # Totals: alice = 11 + (-1) = 10; bob = -1 + 11 = 10 — tied for 1st
    assert by_user["alice"]["total_score"] == 10
    assert by_user["bob"]["total_score"] == 10
    assert by_user["alice"]["games_won"] == 1
    assert by_user["bob"]["games_won"] == 1
    assert by_user["alice"]["avg_position"] == 1.5
    assert by_user["bob"]["avg_position"] == 1.5


def test_hit_streak_across_rounds(client):
    """Two consecutive hits → streak=2."""
    alice = register_and_login(client, "alice", "alice@example.com")
    bob   = register_and_login(client, "bob",   "bob@example.com")
    code  = client.post("/games", headers=alice).json()["code"]
    client.post(f"/games/{code}/join", headers=bob)
    client.post(f"/games/{code}/start", headers=alice)
    # Round 1 cards=4: alice bid 1 hit → +11; bob bid 1 tricks 3 miss → -2
    client.post(f"/games/{code}/rounds", json={"cards_per_player": 4}, headers=alice)
    client.post(f"/games/{code}/rounds/1/bid", json={"bid": 1}, headers=alice)
    client.post(f"/games/{code}/rounds/1/bid", json={"bid": 1}, headers=bob)
    client.post(f"/games/{code}/rounds/1/results", headers=alice, json={
        "results": [{"username": "alice", "tricks_won": 1},
                    {"username": "bob",   "tricks_won": 3}],
    })
    # Round 2 cards=4: alice bid 2 hit → +12; bob bid 1 tricks 2 miss → -1
    client.post(f"/games/{code}/rounds", json={"cards_per_player": 4}, headers=alice)
    client.post(f"/games/{code}/rounds/2/gm-bid", json={"username": "bob", "bid": 1}, headers=alice)
    client.post(f"/games/{code}/rounds/2/gm-bid", json={"username": "alice", "bid": 2}, headers=alice)
    client.post(f"/games/{code}/rounds/2/results", headers=alice, json={
        "results": [{"username": "alice", "tricks_won": 2},
                    {"username": "bob",   "tricks_won": 2}],
    })
    client.post(f"/games/{code}/finish", headers=alice)

    entries = client.get("/stats/leaderboard", headers=alice).json()
    by_user = {e["username"]: e for e in entries}
    assert by_user["alice"]["longest_hit_streak"] == 2
    assert by_user["bob"]["longest_hit_streak"] == 0
    # best_round_score alice: round 1 = 11 (bid=1), round 2 = 12 (bid=2)
    assert by_user["alice"]["best_round_score"] == 12
    assert by_user["alice"]["worst_round_score"] == 11


def test_me_includes_new_metrics(client):
    _, alice, _ = _finished_game(client)
    body = client.get("/stats/me", headers=alice).json()
    for field in ("win_rate", "avg_score_per_round", "avg_score_per_game",
                  "avg_position", "best_round_score", "worst_round_score",
                  "longest_hit_streak"):
        assert field in body
    assert body["avg_score_per_round"] == 11.0
    assert body["avg_position"] == 1.0
    assert body["longest_hit_streak"] == 1


def test_me_new_metrics_no_games(client):
    alice = register_and_login(client, "alice", "alice@example.com")
    body = client.get("/stats/me", headers=alice).json()
    assert body["win_rate"] == -1
    assert body["avg_score_per_round"] == -1
    assert body["avg_position"] == -1
    assert body["longest_hit_streak"] == 0
    assert body["best_round_score"] is None


# ---------------------------------------------------------------------------
# skill_score (fairness metric: per-round normalized delta × 100)
# ---------------------------------------------------------------------------

def test_skill_score_field_present(client):
    _finished_game(client)
    alice = register_and_login(client, "alice", "alice@example.com")
    entries = client.get("/stats/leaderboard", headers=alice).json()
    assert "skill_score" in entries[0]


def test_skill_score_single_round(client):
    """c=3, alice hits +11 → norm 0.875; bob misses −1 → norm 0.125.
    Mean 0.5 → alice +0.375 = +37.5%, bob −37.5%."""
    _finished_game(client)
    alice = register_and_login(client, "alice", "alice@example.com")
    entries = client.get("/stats/leaderboard", headers=alice).json()
    by = {e["username"]: e for e in entries}
    assert by["alice"]["skill_score"] == 37.5
    assert by["bob"]["skill_score"] == -37.5


def test_skill_score_tied_round_is_zero(client):
    """Both players end with identical score → delta 0 for both."""
    # alice bid 1 hit 1 → +11; bob bid 2 hit 2 → +12. cards=4 so sum bids 3 ≠ 4.
    # Scores 11 vs 12 — not tied. Use bid 1 hit 1 for both → both +11.
    # cards=3, bids sum 2 (last-bidder forbidden=2, 1 OK), tricks sum must = 3.
    # tricks alice=1 bob=1 → sum 2 ≠ 3. Invalid.
    # Use cards=4: alice bid 1 hit 1, bob bid 1 hit 1. Tricks sum 2 ≠ 4. Invalid.
    # Swap: both bid 2 hit 2. cards=4, bids sum=4. Forbidden for last bidder.
    # Use 3 players? Easier: both bid 2, tricks 2 each, cards=5. bids sum=4≠5.
    # tricks sum = 4 ≠ 5. Invalid.
    # Tricks must sum to cards. Two players both winning 2 tricks = cards 4 but
    # forbidden-bid check blocks 2+2=4. Use cards=5, bid 1+1=2, tricks 2+3 — not tied.
    # Simplest tied: both bid 0 hit 0 but then tricks sum=0 ≠ cards.
    # Can't have both players tied in raw score in a single round because one
    # must win more tricks than the other (tricks sum = cards, non-zero).
    # Instead, verify across two rounds: swap wins so totals tie (already tested
    # in test_tied_winners_get_fractional_position_and_shared_win). Here verify
    # that the skill_score across those two mirror rounds sums to 0.
    alice = register_and_login(client, "alice", "alice@example.com")
    bob   = register_and_login(client, "bob",   "bob@example.com")
    code  = client.post("/games", headers=alice).json()["code"]
    client.post(f"/games/{code}/join", headers=bob)
    client.post(f"/games/{code}/start", headers=alice)
    client.post(f"/games/{code}/rounds", json={"cards_per_player": 3}, headers=alice)
    client.post(f"/games/{code}/rounds/1/bid", json={"bid": 1}, headers=alice)
    client.post(f"/games/{code}/rounds/1/bid", json={"bid": 1}, headers=bob)
    client.post(f"/games/{code}/rounds/1/results", headers=alice, json={
        "results": [{"username": "alice", "tricks_won": 1},
                    {"username": "bob",   "tricks_won": 2}],
    })
    client.post(f"/games/{code}/rounds", json={"cards_per_player": 3}, headers=alice)
    client.post(f"/games/{code}/rounds/2/gm-bid", json={"username": "bob", "bid": 1}, headers=alice)
    client.post(f"/games/{code}/rounds/2/gm-bid", json={"username": "alice", "bid": 1}, headers=alice)
    client.post(f"/games/{code}/rounds/2/results", headers=alice, json={
        "results": [{"username": "alice", "tricks_won": 2},
                    {"username": "bob",   "tricks_won": 1}],
    })
    client.post(f"/games/{code}/finish", headers=alice)

    entries = client.get("/stats/leaderboard", headers=alice).json()
    by = {e["username"]: e for e in entries}
    # Round 1: alice +37.5, bob −37.5. Round 2: alice −37.5, bob +37.5. Avg = 0 for both.
    assert by["alice"]["skill_score"] == 0.0
    assert by["bob"]["skill_score"] == 0.0


def test_leaderboard_sorted_by_skill_score(client):
    _finished_game(client)
    alice = register_and_login(client, "alice", "alice@example.com")
    entries = client.get("/stats/leaderboard", headers=alice).json()
    scores = [e["skill_score"] for e in entries]
    assert scores == sorted(scores, reverse=True)
    # Sanity: winner of the single-round game leads
    assert entries[0]["username"] == "alice"


def test_skill_score_variant_aware_bounds(client):
    """Pirat Bridge has different min/max per round (min=-2c, max=10+2c).
    Verify skill_score still resolves correctly under that scoring."""
    alice = register_and_login(client, "alice", "alice@example.com")
    bob   = register_and_login(client, "bob",   "bob@example.com")
    code  = client.post("/games", headers=alice).json()["code"]
    client.post(f"/games/{code}/join", headers=bob)
    client.post(f"/games/{code}/variant", json={"variant": "pirat_bridge"}, headers=alice)
    client.post(f"/games/{code}/start", headers=alice)
    # cards=3: alice bid 1 hit 1 → 10+2*1=12; bob bid 1 tricks 2 miss |1-2|=1 → -2
    # Bounds (pirat_bridge, c=3): lo=-6, hi=16, span=22
    # alice norm = (12-(-6))/22 = 18/22 ≈ 0.8182
    # bob   norm = (-2-(-6))/22 =  4/22 ≈ 0.1818
    # round_mean = 0.5; alice delta ≈ +0.3182 → +31.82%
    client.post(f"/games/{code}/rounds", json={"cards_per_player": 3}, headers=alice)
    client.post(f"/games/{code}/rounds/1/bid", json={"bid": 1}, headers=alice)
    client.post(f"/games/{code}/rounds/1/bid", json={"bid": 1}, headers=bob)
    client.post(f"/games/{code}/rounds/1/results", headers=alice, json={
        "results": [{"username": "alice", "tricks_won": 1},
                    {"username": "bob",   "tricks_won": 2}],
    })
    client.post(f"/games/{code}/finish", headers=alice)

    entries = client.get("/stats/leaderboard", headers=alice).json()
    by = {e["username"]: e for e in entries}
    assert by["alice"]["skill_score"] == 31.82
    assert by["bob"]["skill_score"] == -31.82
