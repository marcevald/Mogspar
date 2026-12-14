"""Player search endpoint tests."""

from conftest import client, register_and_login  # noqa: F401


# ---------------------------------------------------------------------------
# GET /players
# ---------------------------------------------------------------------------

def test_search_players_returns_200(client):
    register_and_login(client, "alice", "alice@example.com")
    alice = register_and_login(client, "alice", "alice@example.com")
    assert client.get("/players", headers=alice).status_code == 200


def test_search_players_returns_list(client):
    alice = register_and_login(client, "alice", "alice@example.com")
    # alice's Player record exists after creating a game
    client.post("/games", headers=alice)
    resp = client.get("/players", headers=alice)
    assert isinstance(resp.json(), list)


def test_search_players_by_prefix(client):
    alice = register_and_login(client, "alice", "alice@example.com")
    register_and_login(client, "bob", "bob@example.com")
    # create games so Player records are created
    alice_headers = alice
    bob_headers   = register_and_login(client, "bob", "bob@example.com")
    client.post("/games", headers=alice_headers)
    client.post("/games", headers=bob_headers)

    resp = client.get("/players?q=ali", headers=alice_headers)
    usernames = [p["username"] for p in resp.json()]
    assert "alice" in usernames
    assert "bob" not in usernames


def test_search_players_empty_query_returns_all(client):
    alice = register_and_login(client, "alice", "alice@example.com")
    bob   = register_and_login(client, "bob",   "bob@example.com")
    client.post("/games", headers=alice)
    client.post("/games", headers=bob)

    resp = client.get("/players", headers=alice)
    usernames = {p["username"] for p in resp.json()}
    assert {"alice", "bob"} == usernames


def test_search_players_requires_auth(client):
    assert client.get("/players").status_code == 401


def test_search_players_includes_guest_players(client):
    """Players created via gm-add (no user account) also appear in search."""
    alice = register_and_login(client, "alice", "alice@example.com")
    bob   = register_and_login(client, "bob",   "bob@example.com")
    code  = client.post("/games", headers=alice).json()["code"]
    client.post(f"/games/{code}/join", headers=bob)
    client.post(f"/games/{code}/gm-add", json={"username": "guest_joe"}, headers=alice)

    resp = client.get("/players?q=guest", headers=alice)
    usernames = [p["username"] for p in resp.json()]
    assert "guest_joe" in usernames


def test_search_player_shape(client):
    alice = register_and_login(client, "alice", "alice@example.com")
    client.post("/games", headers=alice)
    resp = client.get("/players?q=alice", headers=alice)
    assert len(resp.json()) > 0
    player = resp.json()[0]
    assert "username" in player
    assert "is_registered" in player


def test_search_players_returns_at_most_20_by_default(client):
    alice = register_and_login(client, "alice", "alice@example.com")
    code = client.post("/games", headers=alice).json()["code"]
    for i in range(25):
        client.post(f"/games/{code}/gm-add", json={"username": f"guest{i:02d}"}, headers=alice)
    assert len(client.get("/players", headers=alice).json()) == 20


def test_search_players_limit_lists_everyone(client):
    alice = register_and_login(client, "alice", "alice@example.com")
    code = client.post("/games", headers=alice).json()["code"]
    for i in range(25):
        client.post(f"/games/{code}/gm-add", json={"username": f"guest{i:02d}"}, headers=alice)
    resp = client.get("/players?limit=500", headers=alice)
    assert len(resp.json()) == 26   # the 25 guests and alice


def test_search_players_limit_out_of_range_rejected(client):
    alice = register_and_login(client, "alice", "alice@example.com")
    assert client.get("/players?limit=0", headers=alice).status_code == 422
    assert client.get("/players?limit=501", headers=alice).status_code == 422


# ---------------------------------------------------------------------------
# GET /players/frequent: who the logged-in User has played the most games with
# ---------------------------------------------------------------------------

def _game_with(client, gm_headers, names, finish=True, variant="mogspar"):
    """A game of the GM plus name-only Players `names`, started and, by default, finished."""
    code = client.post("/games", json={"variant": variant}, headers=gm_headers).json()["code"]
    for name in names:
        client.post(f"/games/{code}/gm-add", json={"username": name}, headers=gm_headers)
    client.post(f"/games/{code}/start", headers=gm_headers)
    if finish:
        assert client.post(f"/games/{code}/finish", headers=gm_headers).status_code == 200
    return code


def test_frequent_players_most_games_first(client):
    alice = register_and_login(client, "alice", "alice@example.com")
    _game_with(client, alice, ["carol", "dave"])
    _game_with(client, alice, ["carol", "erik"])
    _game_with(client, alice, ["carol", "dave"])

    resp = client.get("/players/frequent", headers=alice)
    assert resp.status_code == 200
    assert [(p["username"], p["games_together"]) for p in resp.json()] == [
        ("carol", 3), ("dave", 2), ("erik", 1),
    ]


def test_frequent_players_ties_by_name(client):
    alice = register_and_login(client, "alice", "alice@example.com")
    _game_with(client, alice, ["zoe", "bo"])
    assert [p["username"] for p in client.get("/players/frequent", headers=alice).json()] == ["bo", "zoe"]


def test_frequent_players_leaves_out_yourself(client):
    alice = register_and_login(client, "alice", "alice@example.com")
    _game_with(client, alice, ["carol"])
    assert "alice" not in [p["username"] for p in client.get("/players/frequent", headers=alice).json()]


def test_frequent_players_counts_only_finished_games(client):
    alice = register_and_login(client, "alice", "alice@example.com")
    _game_with(client, alice, ["carol"])
    _game_with(client, alice, ["dave"], finish=False)          # still active
    code = client.post("/games", headers=alice).json()["code"]  # still in the lobby
    client.post(f"/games/{code}/gm-add", json={"username": "erik"}, headers=alice)

    assert [p["username"] for p in client.get("/players/frequent", headers=alice).json()] == ["carol"]


def test_frequent_players_differ_per_user(client):
    alice = register_and_login(client, "alice", "alice@example.com")
    bob = register_and_login(client, "bob", "bob@example.com")
    _game_with(client, alice, ["carol"])
    _game_with(client, bob, ["dave"])

    assert [p["username"] for p in client.get("/players/frequent", headers=alice).json()] == ["carol"]
    assert [p["username"] for p in client.get("/players/frequent", headers=bob).json()] == ["dave"]


def test_frequent_players_counts_games_you_joined(client):
    """A game counts for every Player in it, not only for its game master."""
    alice = register_and_login(client, "alice", "alice@example.com")
    bob = register_and_login(client, "bob", "bob@example.com")
    code = client.post("/games", headers=alice).json()["code"]
    client.post(f"/games/{code}/join", headers=bob)
    client.post(f"/games/{code}/gm-add", json={"username": "carol"}, headers=alice)
    client.post(f"/games/{code}/start", headers=alice)
    client.post(f"/games/{code}/finish", headers=alice)

    frequent = client.get("/players/frequent", headers=bob).json()
    assert [(p["username"], p["is_registered"]) for p in frequent] == [("alice", True), ("carol", False)]


def test_frequent_players_at_most_8(client):
    alice = register_and_login(client, "alice", "alice@example.com")
    _game_with(client, alice, [f"guest{i}" for i in range(10)])
    assert len(client.get("/players/frequent", headers=alice).json()) == 8


def test_frequent_players_empty_without_games(client):
    alice = register_and_login(client, "alice", "alice@example.com")
    assert client.get("/players/frequent", headers=alice).json() == []


def test_frequent_players_of_one_variant_count_only_its_games(client):
    alice = register_and_login(client, "alice", "alice@example.com")
    _game_with(client, alice, ["carol", "dave"])
    _game_with(client, alice, ["carol"])
    _game_with(client, alice, ["erik"], variant="pirat_bridge")

    def frequent(query=""):
        return [(p["username"], p["games_together"]) for p in client.get(f"/players/frequent{query}", headers=alice).json()]

    assert frequent("?variant=pirat_bridge") == [("erik", 1)]
    assert frequent("?variant=mogspar") == [("carol", 2), ("dave", 1)]
    assert frequent() == [("carol", 2), ("dave", 1), ("erik", 1)]


def test_frequent_players_refuses_an_unknown_variant(client):
    alice = register_and_login(client, "alice", "alice@example.com")
    assert client.get("/players/frequent?variant=poker", headers=alice).status_code == 422


def test_frequent_players_requires_auth(client):
    assert client.get("/players/frequent").status_code == 401


def test_search_players_a_to_z_ignores_case(client):
    alice = register_and_login(client, "alice", "alice@example.com")
    code = client.post("/games", headers=alice).json()["code"]
    for name in ("Bo", "carl", "Anna"):
        client.post(f"/games/{code}/gm-add", json={"username": name}, headers=alice)
    names = [p["username"] for p in client.get("/players", headers=alice).json()]
    assert names == ["alice", "Anna", "Bo", "carl"]
