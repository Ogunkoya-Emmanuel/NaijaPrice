"""
Fake-price attack test: runs the same attacks against a running NaijaPrice API
and prints what happened, so you can see the protections working.

    python tools/attack_test.py http://localhost:8000

Use a LOCAL / test database - it submits real (fake) prices. For the clearest
results, first empty Mile 12 Market so it acts like a market nobody has reported yet:
    DELETE FROM price_submissions WHERE market_id = (SELECT id FROM markets WHERE name = 'Mile 12 Market');
The beans "normal price" line is printed for reference; check yours with
city_reference_price() if your data differs.
"""
import json, sys, uuid, urllib.request as u, urllib.error

BASE = sys.argv[1]


def get(path):
    return json.load(u.urlopen(BASE + path))


def submit(commodity_id, market_id, price, device=None):
    headers = {"Content-Type": "application/json", "User-Agent": "attack-test"}
    if device:
        headers["X-Device-Id"] = device
    req = u.Request(BASE + "/prices/submit", method="POST", headers=headers,
                    data=json.dumps({"commodity_id": commodity_id, "market_id": market_id, "price_ngn": price}).encode())
    try:
        r = json.load(u.urlopen(req))
        return "flagged:" + r["flag_reason"] if r["is_flagged"] else "accepted"
    except urllib.error.HTTPError as e:
        return f"REJECTED {e.code}"


def market_price(commodity_id, city, market_name):
    rows = get(f"/prices/compare?commodity_id={commodity_id}&city={city}")["markets"]
    for r in rows:
        if r["market_name"] == market_name:
            people = r.get("contributor_count")
            return f"SHOWN as verified: N{r['median_price']:,.0f} ({r['submission_count']} reports" + (f", {people} people)" if people is not None else ")")
    return "not shown (not enough trusted reports)"


def dev():
    return uuid.uuid4().hex


C = {c["name"]: c["id"] for c in get("/commodities/")}
M = {m["name"]: m["id"] for m in get("/markets/?city=Lagos")}
BEANS, GARRI, TOMATO, YAM = C["Beans Brown"], C["Garri White"], C["Tomatoes Fresh"], C["Yam Tuber"]
MILE12, OSHODI = M["Mile 12 Market"], M["Oshodi Market"]

print(f"\n===== {BASE} =====")
print("Check the normal price first: python -c \"from app.services.trust_score import city_reference_price ...\"\n")

# A. One phone, 3 different-looking fake prices, at a market nobody has reported yet
one_phone = dev()
res = [submit(BEANS, MILE12, p, one_phone) for p in (1700, 1690, 1710)]
print("A. ONE phone sends 3 fake beans prices (N1,700 / 1,690 / 1,710 - high but inside the city range) to empty Mile 12")
print("   submissions:", res)
print("   Mile 12 beans now:", market_price(BEANS, "Lagos", "Mile 12 Market"), "\n")

# A2. Three NEW phones, believable price, empty market (trust scores)
res = [submit(C["Rice Local Broken"], MILE12, p, dev()) for p in (2600, 2610, 2590)]
print("A2. THREE brand-new phones send rice (local broken) prices to empty Mile 12")
print("   submissions:", res)
print("   Mile 12 rice now:", market_price(C["Rice Local Broken"], "Lagos", "Mile 12 Market"), "\n")

# B. Three phones, wildly high price, empty market
res = [submit(GARRI, MILE12, 3000, dev()) for _ in range(3)]
print("B. THREE phones each send garri at N3,000 (normal ~N880) to empty Mile 12")
print("   submissions:", res)
print("   Mile 12 garri now:", market_price(GARRI, "Lagos", "Mile 12 Market"), "\n")

# C. Fakes mixed into a market that already has honest reports
before = market_price(BEANS, "Lagos", "Oshodi Market")
res = [submit(BEANS, OSHODI, p, dev()) for p in (1850, 1860)]
print("C. TWO phones push Oshodi beans to N1,850 / N1,860 (inside the city range) among honest reports")
print("   before:", before)
print("   submissions:", res)
print("   after: ", market_price(BEANS, "Lagos", "Oshodi Market"), "\n")

# D. A script hammering the API from one device
spam_device = dev()
items = list(C.values())
res = [submit(items[i % len(items)], OSHODI, 1000 + i, spam_device) for i in range(25)]
print("D. ONE device fires 25 submissions in a few seconds")
print("   accepted/flagged:", sum(not r.startswith("REJECTED") for r in res), " rejected:", sum(r.startswith("REJECTED") for r in res), "\n")

# E. Honest shoppers + a typo fix
people = [dev() for _ in range(4)]
typo = submit(TOMATO, MILE12, 13500, people[0])
fixed = submit(TOMATO, MILE12, 1350, people[0])
others = [submit(TOMATO, MILE12, p, d) for p, d in ((1400, people[1]), (1380, people[2]), (1420, people[3]))]
print("E. HONEST: 4 new shoppers report tomatoes at Mile 12; first one typos N13,500 then corrects to N1,350")
print("   typo:", typo, "| correction:", fixed, "| others:", others)
print("   Mile 12 tomatoes now:", market_price(TOMATO, "Lagos", "Mile 12 Market"), "\n")

# F. Two different shoppers see the same round price within seconds
a, b = submit(YAM, MILE12, 2400, dev()), submit(YAM, MILE12, 2400, dev())
print("F. HONEST: two different shoppers both report yam at N2,400 seconds apart")
print("   first:", a, "| second:", b)
