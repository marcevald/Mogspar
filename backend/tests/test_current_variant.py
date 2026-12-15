"""The current game on a User's account: which game (Møgspar or Pirat Bridge) the app shows them."""

from conftest import client, me, register_and_login  # noqa: F401


def set_current(client, headers, variant):
    return client.post("/auth/current-variant", json={"variant": variant}, headers=headers)


def test_a_new_user_has_no_current_game(client):
    headers = register_and_login(client)

    assert me(client, headers)["current_variant"] is None


def test_setting_the_current_game(client):
    headers = register_and_login(client)

    resp = set_current(client, headers, "pirat_bridge")

    assert resp.status_code == 200
    assert resp.json()["current_variant"] == "pirat_bridge"
    assert me(client, headers)["current_variant"] == "pirat_bridge"


def test_an_unknown_game_type_is_refused(client):
    headers = register_and_login(client)

    assert set_current(client, headers, "chess").status_code == 422
    assert me(client, headers)["current_variant"] is None


def test_needs_a_login(client):
    assert client.post("/auth/current-variant", json={"variant": "mogspar"}).status_code == 401


def test_the_game_list_filters_by_type(client):
    headers = register_and_login(client)
    mog = client.post("/games", json={"variant": "mogspar"}, headers=headers).json()["code"]
    pirat = client.post("/games", json={"variant": "pirat_bridge"}, headers=headers).json()["code"]

    only_mog = client.get("/games?variant=mogspar", headers=headers).json()
    only_pirat = client.get("/games?variant=pirat_bridge", headers=headers).json()
    everything = client.get("/games", headers=headers).json()

    assert [g["code"] for g in only_mog] == [mog]
    assert [g["code"] for g in only_pirat] == [pirat]
    assert {g["code"] for g in everything} == {mog, pirat}


def test_an_unknown_type_in_the_game_list_is_refused(client):
    headers = register_and_login(client)

    assert client.get("/games?variant=chess", headers=headers).status_code == 422


def test_switching_a_lobby_game_moves_the_gm_too(client):
    headers = register_and_login(client)
    set_current(client, headers, "mogspar")
    code = client.post("/games", json={"variant": "mogspar"}, headers=headers).json()["code"]

    resp = client.post(f"/games/{code}/variant", json={"variant": "pirat_bridge"}, headers=headers)

    assert resp.status_code == 200
    assert me(client, headers)["current_variant"] == "pirat_bridge"


def test_a_refused_lobby_switch_leaves_the_current_game(client):
    gm = register_and_login(client)
    other = register_and_login(client, "bob", "bob@example.com")
    set_current(client, other, "mogspar")
    code = client.post("/games", json={"variant": "mogspar"}, headers=gm).json()["code"]
    client.post(f"/games/{code}/join", headers=other)

    resp = client.post(f"/games/{code}/variant", json={"variant": "pirat_bridge"}, headers=other)

    assert resp.status_code == 403
    assert me(client, other)["current_variant"] == "mogspar"
