"""Fake-price protection, tested through the real API."""
from starlette.requests import Request
from app.services.submitter import client_ip
from app.services.trust_score import contributor_trust


def dev(n):
    return f"device{n:04d}abcd"


def lagos_market(client, commodity_id, name):
    rows = client.get(f"/prices/compare?commodity_id={commodity_id}&city=Lagos").json()["markets"]
    return next((r for r in rows if r["market_name"] == name), None)


def test_one_phone_cannot_create_a_verified_price(client, submit, ids):
    for p in (1250, 1260, 1240):
        assert submit(ids["beans"], ids["mile12"], p, dev(1)).status_code == 201
    assert lagos_market(client, ids["beans"], "Mile 12 Market") is None


def test_three_brand_new_phones_are_not_enough_but_four_are(client, submit, ids):
    for n in range(3):
        submit(ids["beans"], ids["mile12"], 1300 + n, dev(n), ip=f"10.0.0.{n}")
    assert lagos_market(client, ids["beans"], "Mile 12 Market") is None  # 3 x 0.6 trust = 1.8 < 2.0
    submit(ids["beans"], ids["mile12"], 1310, dev(9), ip="10.0.0.9")
    row = lagos_market(client, ids["beans"], "Mile 12 Market")
    assert row is not None and row["contributor_count"] == 4


def test_contributors_with_clean_history_count_fully(client, add_report, ids):
    for person in ("alice", "bola", "chidi"):
        for k in range(5):  # 5 clean reports from days ago -> full trust
            add_report(ids["wheat"], ids["oshodi"], 3000 + k, person, days_ago=3 + k)
        add_report(ids["beans"], ids["mile12"], 1300, person)
    row = lagos_market(client, ids["beans"], "Mile 12 Market")
    assert row is not None and row["contributor_count"] == 3 and row["trust_total"] == 3.0


def test_price_far_from_city_normal_is_set_aside(client, submit, add_report, ids):
    for i, market in enumerate(ids["lagos_markets"][:5]):
        add_report(ids["beans"], market, 1290 + 5 * i, f"honest{i}")
    r = submit(ids["beans"], ids["mile12"], 3000, dev(1)).json()
    assert r["is_flagged"] and r["flag_reason"] == "outside_city_range"
    assert 1250 < r["reference_price"] < 1350


def test_national_band_used_when_city_has_no_reports(submit, ids):
    r = submit(ids["beans"], ids["mile12"], 5000, dev(1)).json()
    assert r["is_flagged"] and r["flag_reason"] == "outside_national_range"


def test_mad_removes_fakes_hiding_inside_the_band(client, add_report, ids):
    for i, p in enumerate((1190, 1200, 1210, 1220)):
        add_report(ids["beans"], ids["oshodi"], p, f"honest{i}")
    for i in range(2):
        add_report(ids["beans"], ids["oshodi"], 1700, f"faker{i}")
    row = lagos_market(client, ids["beans"], "Oshodi Market")
    assert 1190 <= row["median_price"] <= 1220
    assert row["outliers_removed"] == 2 and row["contributor_count"] == 4


def test_speed_limit_per_device(submit, ids, db_setup):
    commodity_ids = list(db_setup["commodities"].values())
    codes = [submit(commodity_ids[i], ids["oshodi"], 1000, dev(1)).status_code for i in range(21)]
    assert codes[:20] == [201] * 20 and codes[20] == 429


def test_same_price_from_two_people_is_fine_but_double_tap_is_rejected(submit, ids):
    assert submit(ids["beans"], ids["mile12"], 1400, dev(1)).status_code == 201
    assert submit(ids["beans"], ids["mile12"], 1400, dev(2)).status_code == 201   # different person
    assert submit(ids["beans"], ids["mile12"], 1400, dev(1)).status_code == 429   # same person, same price


def test_resubmitting_replaces_your_earlier_price(client, submit, add_report, ids):
    for person in ("a1", "b2", "c3"):
        for k in range(5):
            add_report(ids["wheat"], ids["oshodi"], 3000, person, days_ago=2 + k)
        add_report(ids["beans"], ids["mile12"], 1300, person)
    assert submit(ids["beans"], ids["mile12"], 1250, dev(7)).json()["replaced_previous"] is False
    assert submit(ids["beans"], ids["mile12"], 1330, dev(7)).json()["replaced_previous"] is True
    row = lagos_market(client, ids["beans"], "Mile 12 Market")
    assert row["contributor_count"] == 4  # the corrected person counted once
    assert row["submission_count"] == 5


def test_people_whose_reports_keep_getting_flagged_lose_trust(db, add_report, ids):
    for k in range(4):
        add_report(ids["beans"], ids["mile12"], 9000, "careless", days_ago=2 + k, flagged=True)
    for k in range(6):
        add_report(ids["beans"], ids["mile12"], 1300, "reliable", days_ago=2 + k)
    trust = contributor_trust(db, ["careless", "reliable", "newbie"])
    assert trust["careless"] == 0.2 and trust["reliable"] == 1.0 and trust["newbie"] == 0.6


def test_demo_data_is_labelled(client, add_report, ids):
    for i in range(3):
        add_report(ids["beans"], ids["mile12"], 1300 + i, f"demo{i}", demo=True)
    row = lagos_market(client, ids["beans"], "Mile 12 Market")
    assert row["demo_share"] == 1.0


def test_client_ip_ignores_spoofed_entries():
    scope = {"type": "http", "headers": [(b"x-forwarded-for", b"6.6.6.6, 41.58.1.2")], "client": ("10.1.1.1", 1)}
    # with one trusted proxy, only the right-most entry (added by the proxy) is believed
    assert client_ip(Request(scope)) == "41.58.1.2"


def test_crowd_answers_are_remembered_but_cleared_by_a_submission(client, submit, add_report, ids):
    for person in ("p1", "p2", "p3"):
        for k in range(5):
            add_report(ids["wheat"], ids["oshodi"], 3000, person, days_ago=2 + k)
        add_report(ids["beans"], ids["mile12"], 1300, person)
    url = f"/prices/compare?commodity_id={ids['beans']}&city=Lagos"
    first = client.get(url)
    second = client.get(url)
    assert first.headers["x-cache"] == "MISS" and second.headers["x-cache"] == "HIT"
    assert submit(ids["beans"], ids["mile12"], 1320, dev(5)).status_code == 201
    third = client.get(url)
    assert third.headers["x-cache"] == "MISS"  # the new report is visible straight away
    row = next(r for r in third.json()["markets"] if r["market_name"] == "Mile 12 Market")
    assert row["contributor_count"] == 4


def test_reference_data_is_cached_for_browsers_too(client, ids):
    r = client.get(f"/prices/trends/{ids['beans']}")
    assert "max-age=600" in r.headers["cache-control"]
    assert client.get(f"/prices/trends/{ids['beans']}").headers["x-cache"] == "HIT"
    # errors are never cached
    assert client.get("/prices/trends/999999").status_code == 404
    assert client.get("/prices/trends/999999").headers.get("x-cache") != "HIT"
