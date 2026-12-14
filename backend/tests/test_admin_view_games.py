"""Admins may read any game, seat or not; everyone else only the games they sit in."""

from conftest import bid_round, make_active_game, register_and_login
from test_admin import admin_header, finished_game


def start_round_with_bids(client, code, alice, bob):
    client.post(f"/games/{code}/rounds", json={"cards_per_player": 1}, headers=alice)
    bid_round(client, code, 1, alice, bob, alice_bid=1, bob_bid=1)


def score_round(client, code, alice):
    resp = client.post(f"/games/{code}/rounds/1/results", headers=alice, json={
        "results": [{"username": "alice", "tricks_won": 1}, {"username": "bob", "tricks_won": 0}],
    })
    assert resp.status_code == 200, resp.text


def test_an_admin_without_a_seat_reads_the_round_results_and_scoreboard(client):
    code, (alice, bob) = make_active_game(client, "alice", "bob")
    start_round_with_bids(client, code, alice, bob)
    boss = admin_header(client)

    assert client.get(f"/games/{code}/rounds/1", headers=boss).status_code == 200
    score_round(client, code, alice)
    assert client.get(f"/games/{code}/rounds/1/results", headers=boss).status_code == 200
    assert client.get(f"/games/{code}/score", headers=boss).status_code == 200


def test_a_user_without_a_seat_is_still_refused(client):
    code, (alice, bob) = make_active_game(client, "alice", "bob")
    start_round_with_bids(client, code, alice, bob)
    carl = register_and_login(client, "carl", "carl@example.com")

    for path in (f"/games/{code}/rounds/1", f"/games/{code}/rounds/1/results", f"/games/{code}/score"):
        resp = client.get(path, headers=carl)
        assert resp.status_code == 403, path
        assert resp.json()["detail"] == "You are not a player in this game"


def test_an_admin_without_a_seat_still_cannot_bid(client):
    code, (alice, bob) = make_active_game(client, "alice", "bob")
    client.post(f"/games/{code}/rounds", json={"cards_per_player": 1}, headers=alice)
    boss = admin_header(client)

    resp = client.post(f"/games/{code}/rounds/1/bid", json={"bid": 0}, headers=boss)
    assert resp.status_code == 403


def test_an_admin_without_a_seat_reads_a_finished_games_stats(client):
    alice = register_and_login(client, "alice", "alice@example.com")
    bob = register_and_login(client, "bob", "bob@example.com")
    code = finished_game(client, alice, bob)
    boss = admin_header(client)
    carl = register_and_login(client, "carl", "carl@example.com")

    assert client.get(f"/stats/scoped?scope=game&game_code={code}", headers=boss).status_code == 200
    assert client.get(f"/stats/scoped?scope=game&game_code={code}", headers=carl).status_code == 403
