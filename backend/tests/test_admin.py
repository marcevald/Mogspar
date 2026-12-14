"""The admin page's API: the User list and deleting a User."""

from scripts import set_admin

from conftest import login, make_active_game, me, register_and_login


def make_admin(username):
    assert set_admin.main([username]) == 0


def admin_header(client, username="boss"):
    headers = register_and_login(client, username, f"{username}@example.com")
    make_admin(username)
    return headers


def users_by_name(client, headers):
    resp = client.get("/admin/users", headers=headers)
    assert resp.status_code == 200, resp.text
    return {u["username"]: u for u in resp.json()}


# ---------------------------------------------------------------------------
# Who may use it


def test_a_user_who_is_not_admin_is_refused(client):
    headers = register_and_login(client, "alice", "alice@example.com")
    assert client.get("/admin/users", headers=headers).status_code == 403
    assert client.delete("/admin/users/1", headers=headers).status_code == 403


def test_no_login_is_refused(client):
    assert client.get("/admin/users").status_code == 401


def test_me_says_whether_the_user_is_admin(client):
    alice = register_and_login(client, "alice", "alice@example.com")
    assert me(client, alice)["is_admin"] is False
    boss = admin_header(client)
    assert me(client, boss)["is_admin"] is True


def test_set_admin_refuses_an_unknown_username(client):
    assert set_admin.main(["nobody"]) == 1


def test_set_admin_remove_takes_admin_away(client):
    boss = admin_header(client)
    assert set_admin.main(["boss", "--remove"]) == 0
    assert client.get("/admin/users", headers=boss).status_code == 403


# ---------------------------------------------------------------------------
# The list


def test_lists_every_user_with_email_and_admin_flag(client):
    boss = admin_header(client)
    register_and_login(client, "alice", "alice@example.com")
    users = users_by_name(client, boss)
    assert set(users) == {"boss", "alice"}
    assert users["alice"]["email"] == "alice@example.com"
    assert users["alice"]["is_admin"] is False
    assert users["boss"]["is_admin"] is True


def test_games_played_counts_finished_games_and_active_games_are_listed(client):
    boss = admin_header(client)
    code, (alice_h, bob_h) = make_active_game(client, "alice", "bob")
    # A second game, finished
    code2 = client.post("/games", headers=alice_h).json()["code"]
    client.post(f"/games/{code2}/join", headers=bob_h)
    client.post(f"/games/{code2}/start", headers=alice_h)
    client.post(f"/games/{code2}/finish", headers=alice_h)

    users = users_by_name(client, boss)
    assert users["alice"]["games_played"] == 1
    assert [g["code"] for g in users["alice"]["current_games"]] == [code]
    assert users["alice"]["current_games"][0]["status"] == "active"
    assert users["boss"]["games_played"] == 0
    assert users["boss"]["current_games"] == []


def test_last_seen_is_set_by_login_and_by_using_the_app(client, clock):
    boss = admin_header(client)
    alice = register_and_login(client, "alice", "alice@example.com")
    first = users_by_name(client, boss)["alice"]["last_seen_at"]
    assert first is not None

    clock.advance(hours=2)
    client.get("/games", headers=alice)
    later = users_by_name(client, boss)["alice"]["last_seen_at"]
    assert later > first


def test_last_seen_is_written_at_most_every_few_minutes(client, clock):
    boss = admin_header(client)
    alice = register_and_login(client, "alice", "alice@example.com")
    first = users_by_name(client, boss)["alice"]["last_seen_at"]
    clock.advance(seconds=30)
    client.get("/games", headers=alice)
    assert users_by_name(client, boss)["alice"]["last_seen_at"] == first


# ---------------------------------------------------------------------------
# Deleting


def test_delete_removes_the_account(client):
    boss = admin_header(client)
    register_and_login(client, "alice", "alice@example.com")
    alice_id = users_by_name(client, boss)["alice"]["id"]

    resp = client.delete(f"/admin/users/{alice_id}", headers=boss)
    assert resp.status_code == 200, resp.text
    assert "alice" not in users_by_name(client, boss)
    assert login(client, "alice").status_code == 401


def test_delete_of_an_unknown_user_is_404(client):
    boss = admin_header(client)
    assert client.delete("/admin/users/999999", headers=boss).status_code == 404


def test_admin_cannot_delete_themself(client):
    boss = admin_header(client)
    boss_id = users_by_name(client, boss)["boss"]["id"]
    assert client.delete(f"/admin/users/{boss_id}", headers=boss).status_code == 400


def test_delete_is_refused_while_in_a_current_game_unless_forced(client):
    boss = admin_header(client)
    code, _ = make_active_game(client, "alice", "bob")
    bob_id = users_by_name(client, boss)["bob"]["id"]

    resp = client.delete(f"/admin/users/{bob_id}", headers=boss)
    assert resp.status_code == 409
    assert code in resp.json()["detail"]

    resp = client.delete(f"/admin/users/{bob_id}?force=true", headers=boss)
    assert resp.status_code == 200, resp.text
    assert "bob" not in users_by_name(client, boss)


def test_delete_keeps_history_and_passes_their_games_to_the_admin(client):
    boss = admin_header(client)
    code, (alice_h, bob_h) = make_active_game(client, "alice", "bob")
    client.post(f"/games/{code}/rounds", json={"cards_per_player": 3}, headers=alice_h)
    client.post(f"/games/{code}/rounds/1/bid", json={"bid": 1}, headers=alice_h)
    client.post(f"/games/{code}/rounds/1/bid", json={"bid": 1}, headers=bob_h)
    resp = client.post(f"/games/{code}/rounds/1/results", headers=alice_h, json={
        "results": [{"username": "alice", "tricks_won": 1}, {"username": "bob", "tricks_won": 2}],
    })
    assert resp.status_code in (200, 201), resp.text
    assert client.post(f"/games/{code}/finish", headers=alice_h).status_code == 200
    alice_id = users_by_name(client, boss)["alice"]["id"]

    assert client.delete(f"/admin/users/{alice_id}", headers=boss).status_code == 200

    game = client.get(f"/games/{code}", headers=bob_h).json()
    boss_id = users_by_name(client, boss)["boss"]["id"]
    assert game["game_master_id"] == boss_id
    # alice stays at the table as a name-only Player, with her score
    assert "alice" in [p["username"] for p in game["players"]]
    score = client.get(f"/games/{code}/score", headers=bob_h)
    assert score.status_code == 200
    assert "alice" in score.text


# ---------------------------------------------------------------------------
# Games


def games_by_code(client, headers, status):
    resp = client.get(f"/admin/games?status={status}", headers=headers)
    assert resp.status_code == 200, resp.text
    return {g["code"]: g for g in resp.json()}


def finished_game(client, alice_h, bob_h):
    code = client.post("/games", headers=alice_h).json()["code"]
    client.post(f"/games/{code}/join", headers=bob_h)
    client.post(f"/games/{code}/start", headers=alice_h)
    client.post(f"/games/{code}/finish", headers=alice_h)
    return code


def test_games_are_admins_only(client):
    alice = register_and_login(client, "alice", "alice@example.com")
    assert client.get("/admin/games?status=active", headers=alice).status_code == 403
    assert client.delete("/admin/games/ABCDEF", headers=alice).status_code == 403


def test_active_lists_lobby_active_and_paused_games_and_finished_lists_finished(client):
    boss = admin_header(client)
    active, (alice_h, bob_h) = make_active_game(client, "alice", "bob")
    lobby = client.post("/games", headers=alice_h).json()["code"]
    paused = client.post("/games", headers=alice_h).json()["code"]
    client.post(f"/games/{paused}/join", headers=bob_h)
    client.post(f"/games/{paused}/start", headers=alice_h)
    client.post(f"/games/{paused}/abandon", headers=alice_h)
    finished = finished_game(client, alice_h, bob_h)

    current = games_by_code(client, boss, "active")
    assert set(current) == {active, lobby, paused}
    assert current[paused]["status"] == "abandoned"
    assert set(games_by_code(client, boss, "finished")) == {finished}


def test_a_game_shows_its_players_master_and_times(client):
    boss = admin_header(client)
    code, (alice_h, bob_h) = make_active_game(client, "alice", "bob")
    game = games_by_code(client, boss, "active")[code]
    assert game["game_master_username"] == "alice"
    assert game["players"] == ["alice", "bob"]
    assert game["started_at"] is not None
    assert game["last_activity_at"] >= game["started_at"]
    assert game["rounds_played"] == 0


def test_a_game_in_the_lobby_has_not_started(client):
    boss = admin_header(client)
    alice = register_and_login(client, "alice", "alice@example.com")
    code = client.post("/games", headers=alice).json()["code"]
    game = games_by_code(client, boss, "active")[code]
    assert game["started_at"] is None
    assert game["last_activity_at"] is not None


def test_last_activity_follows_bids(client, clock):
    boss = admin_header(client)
    code, (alice_h, bob_h) = make_active_game(client, "alice", "bob")
    before = games_by_code(client, boss, "active")[code]["last_activity_at"]
    clock.advance(hours=1)
    client.post(f"/games/{code}/rounds", json={"cards_per_player": 3}, headers=alice_h)
    assert client.post(f"/games/{code}/rounds/1/bid", json={"bid": 1}, headers=alice_h).status_code in (200, 201)
    after = games_by_code(client, boss, "active")[code]["last_activity_at"]
    assert after > before


def test_status_must_be_active_or_finished(client):
    boss = admin_header(client)
    assert client.get("/admin/games?status=lobby", headers=boss).status_code == 422


def test_admin_deletes_a_game(client):
    boss = admin_header(client)
    code, (alice_h, _) = make_active_game(client, "alice", "bob")
    assert client.delete(f"/admin/games/{code}", headers=boss).status_code == 200
    assert code not in games_by_code(client, boss, "active")
    assert client.get(f"/games/{code}", headers=alice_h).status_code == 404
    assert users_by_name(client, boss)["alice"]["current_games"] == []


def test_deleting_an_unknown_game_is_404(client):
    boss = admin_header(client)
    assert client.delete("/admin/games/NOPE00", headers=boss).status_code == 404


# ---------------------------------------------------------------------------
# Guests: name-only Players (no User)


def guests_by_name(client, headers):
    resp = client.get("/admin/guests", headers=headers)
    assert resp.status_code == 200, resp.text
    return {g["username"]: g for g in resp.json()}


def lobby_with_guests(client, gm_headers, *names):
    code = client.post("/games", headers=gm_headers).json()["code"]
    for name in names:
        client.post(f"/games/{code}/gm-add", json={"username": name}, headers=gm_headers)
    return code


def test_guests_list_only_name_only_players(client):
    boss = admin_header(client)
    lobby_with_guests(client, boss, "farmor")
    guests = guests_by_name(client, boss)
    assert set(guests) == {"farmor"}
    assert set(guests["farmor"]) == {"id", "username", "created_at", "games_played", "current_games"}


def test_guests_count_finished_games_and_list_current_ones(client):
    boss = admin_header(client)
    done = lobby_with_guests(client, boss, "farmor")
    client.post(f"/games/{done}/start", headers=boss)
    client.post(f"/games/{done}/finish", headers=boss)
    waiting = lobby_with_guests(client, boss, "farmor")

    farmor = guests_by_name(client, boss)["farmor"]
    assert farmor["games_played"] == 1
    assert farmor["current_games"] == [{"code": waiting, "status": "lobby"}]


def test_guests_list_is_for_admins_only(client):
    alice = register_and_login(client, "alice", "alice@example.com")
    assert client.get("/admin/guests", headers=alice).status_code == 403
    assert client.delete("/admin/guests/1", headers=alice).status_code == 403
    assert client.get("/admin/guests").status_code == 401


def test_delete_a_guest_with_no_games(client):
    boss = admin_header(client)
    code = lobby_with_guests(client, boss, "typo")
    guest_id = guests_by_name(client, boss)["typo"]["id"]
    client.delete(f"/games/{code}/players/{guest_id}", headers=boss)   # the GM took them out again

    assert client.delete(f"/admin/guests/{guest_id}", headers=boss).status_code == 200
    assert "typo" not in guests_by_name(client, boss)
    assert client.get("/players?q=typo", headers=boss).json() == []


def test_delete_a_guest_in_a_lobby_asks_for_force(client):
    boss = admin_header(client)
    code = lobby_with_guests(client, boss, "farmor", "ida")
    farmor_id = guests_by_name(client, boss)["farmor"]["id"]

    resp = client.delete(f"/admin/guests/{farmor_id}", headers=boss)
    assert resp.status_code == 409
    assert code in resp.json()["detail"]

    assert client.delete(f"/admin/guests/{farmor_id}?force=true", headers=boss).status_code == 200
    seats = {p["username"]: p["seat_index"] for p in client.get(f"/games/{code}", headers=boss).json()["players"]}
    assert seats == {"boss": 0, "ida": 1}   # the seats close up


def test_delete_a_guest_who_played_a_started_game_refused(client):
    boss = admin_header(client)
    code = lobby_with_guests(client, boss, "farmor")
    client.post(f"/games/{code}/start", headers=boss)
    farmor_id = guests_by_name(client, boss)["farmor"]["id"]

    resp = client.delete(f"/admin/guests/{farmor_id}?force=true", headers=boss)
    assert resp.status_code == 400
    assert code in resp.json()["detail"]
    assert "farmor" in guests_by_name(client, boss)


def test_delete_a_guest_who_played_a_finished_game_refused(client):
    boss = admin_header(client)
    code = lobby_with_guests(client, boss, "farmor")
    client.post(f"/games/{code}/start", headers=boss)
    client.post(f"/games/{code}/finish", headers=boss)
    farmor_id = guests_by_name(client, boss)["farmor"]["id"]

    assert client.delete(f"/admin/guests/{farmor_id}?force=true", headers=boss).status_code == 400


def test_delete_guest_refuses_a_registered_player(client):
    boss = admin_header(client)
    lobby_with_guests(client, boss)   # gives boss a Player
    boss_player = client.get("/players?q=boss", headers=boss).json()[0]["id"]
    assert client.delete(f"/admin/guests/{boss_player}", headers=boss).status_code == 404
    assert client.delete("/admin/guests/99999", headers=boss).status_code == 404
