"""Changing a User's username: their Player is renamed with them, and a new login token is returned."""

from conftest import bearer, client, login, mailbox, me, register, register_and_login  # noqa: F401


def change_username(client, headers, username):
    return client.post("/auth/change-username", json={"username": username}, headers=headers)


def test_change_username_renames_the_user_and_returns_a_token_for_the_new_name(client):
    headers = register_and_login(client)

    resp = change_username(client, headers, "alicia")

    assert resp.status_code == 200
    new_headers = bearer(resp.json()["access_token"])
    assert me(client, new_headers)["username"] == "alicia"
    assert login(client, "alicia").status_code == 200
    assert login(client, "alice").status_code == 401


def test_a_token_for_the_old_name_no_longer_works(client):
    headers = register_and_login(client)

    change_username(client, headers, "alicia")

    assert client.get("/auth/me", headers=headers).status_code == 401


def test_the_users_player_is_renamed_so_games_show_the_new_name(client):
    alice = register_and_login(client)
    code = client.post("/games", headers=alice).json()["code"]

    new_alice = bearer(change_username(client, alice, "alicia").json()["access_token"])

    game = client.get(f"/games/{code}", headers=new_alice).json()
    assert game["game_master_username"] == "alicia"
    assert [p["username"] for p in game["players"]] == ["alicia"]


def test_a_name_another_user_has_is_refused(client):
    alice = register_and_login(client)
    register_and_login(client, "bob", "bob@example.com")

    resp = change_username(client, alice, "bob")

    assert resp.status_code == 400
    assert resp.json()["detail"] == "Username already taken"
    assert me(client, alice)["username"] == "alice"


def test_a_name_a_name_only_player_has_is_refused(client):
    alice = register_and_login(client)
    code = client.post("/games", headers=alice).json()["code"]
    client.post(f"/games/{code}/gm-add", json={"username": "Carl"}, headers=alice)

    resp = change_username(client, alice, "Carl")

    assert resp.status_code == 400
    assert resp.json()["detail"] == "Username already taken"


def test_a_name_with_an_at_sign_is_refused(client):
    alice = register_and_login(client)

    resp = change_username(client, alice, "alice@home")

    assert resp.status_code == 400
    assert resp.json()["detail"] == 'Username cannot contain "@"'


def test_a_name_too_short_is_refused_and_spaces_around_it_are_trimmed(client):
    alice = register_and_login(client)

    assert change_username(client, alice, "al").status_code == 422
    resp = change_username(client, alice, "  alicia  ")
    assert me(client, bearer(resp.json()["access_token"]))["username"] == "alicia"


def test_changing_only_the_case_of_the_own_name_works(client):
    alice = register_and_login(client)

    resp = change_username(client, alice, "Alice")

    assert resp.status_code == 200
    assert me(client, bearer(resp.json()["access_token"]))["username"] == "Alice"


def test_an_unverified_user_cannot_change_their_username(client):
    token = register(client).json()["access_token"]

    assert change_username(client, bearer(token), "alicia").status_code == 403


def test_change_username_needs_a_login(client):
    assert client.post("/auth/change-username", json={"username": "alicia"}).status_code == 401
