"""D73: the simulated businesses of scripts/experiment.py --b2b-compare (scripts/b2b_night.py)."""
import json
import sys
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import b2b_night as N  # noqa: E402

CAFE, HOTEL, GROCER = N.BUYERS


def deal(sku="MILK-1L", packs=2, pack_price=100.0, asking=95.0, **more):
    return {"id": f"d-{sku}", "sku": sku, "packs": packs, "pack_price": pack_price, "asking": asking,
            "status": "open", **more}


def test_rules_are_seeded_so_a_run_can_be_repeated():
    plans = [N.plan(GROCER, deal(sku=f"S{i}"), "pantry", 42, 3) for i in range(30)]
    assert plans == [N.plan(GROCER, deal(sku=f"S{i}"), "pantry", 42, 3) for i in range(30)]
    assert plans != [N.plan(GROCER, deal(sku=f"S{i}"), "pantry", 42, 4) for i in range(30)]  # another night


def test_a_business_ignores_what_it_does_not_use_or_cannot_use():
    assert all(N.plan(CAFE, deal(sku=f"S{i}"), "meat", 42, d).move == "ignore" for i in range(5) for d in range(5))
    assert all(N.plan(CAFE, deal(sku=f"S{i}", packs=CAFE.max_packs + 1), "dairy", 42, 1).move == "ignore"
               for i in range(10))


def test_a_deep_enough_discount_is_taken_a_shallow_one_is_bargained_within_a_stretch():
    moves = {N.plan(HOTEL, deal(sku=f"S{i}", asking=50.0), "dairy", 42, 1).move for i in range(40)}
    assert moves == {"take", "ignore"}  # 50% off beats any target; some nights it needs nothing
    bargains = [p for i in range(40) if (p := N.plan(HOTEL, deal(sku=f"S{i}", asking=99.0), "dairy", 42, 1)).move
                == "bargain"]
    assert bargains and all(p.target_price < p.ceiling < 99.0 for p in bargains)
    assert all(abs((1 - p.ceiling / 100) - (1 - p.target_price / 100)) <= N.STRETCH + 0.011 for p in bargains)


def test_offers_come_up_a_third_of_the_way_and_never_past_the_ceiling():
    assert N.next_offer(80, 95, 90) == 85
    assert N.next_offer(88, 95, 89.5) == 89


class FakeShop:
    """The storefront a business sees, in miniature: one offer per business; the store comes down by 3 a round."""
    def __init__(self, asking):
        self.asking, self.orders, self.window = asking, [], []

    def __call__(self, r: httpx.Request) -> httpx.Response:
        who, path = r.headers["X-User-Id"], r.url.path
        body = json.loads(r.content) if r.content else None
        if path == "/manage/window":
            self.window.append(body["slot"])
            return httpx.Response(200, json={})
        if path == "/business/catalogue":
            return httpx.Response(200, json=[{"sku": "MILK-1L", "category": "dairy"}])
        if path == "/business/offers":
            return httpx.Response(200, json=[deal(id=f"d-{who}", asking=self.asking)])
        if path.endswith("/accept"):
            return httpx.Response(200, json=deal(id=path.split("/")[3], asking=self.asking, status="agreed"))
        if path.endswith("/offers"):
            self.asking -= 3
            status = "agreed" if body["price"] >= self.asking else "open"
            return httpx.Response(200, json=deal(id=path.split("/")[3], asking=self.asking, status=status))
        if path == "/business/orders":
            self.orders.append((who, body["lines"][0]))
            return httpx.Response(201, json={"total": body["lines"][0]["pack_price"] * body["lines"][0]["packs"]})
        return httpx.Response(404)


def test_a_night_answers_every_offer_orders_what_is_agreed_and_closes_the_window():
    shop = FakeShop(asking=60.0)  # 40% off: every business that wants milk tonight takes it
    with httpx.Client(transport=httpx.MockTransport(shop), base_url="http://shop") as c:
        n = N.night(c, 42, 1)
    assert shop.window == ["night", None] and n.offers == 3
    assert n.taken + n.ignored == 3 and n.bargained == n.walked == 0
    assert len(shop.orders) == n.taken and n.ordered_value == 120.0 * n.taken
    assert all(line["deal_id"] and line["pack_price"] == 60.0 for _, line in shop.orders)


def test_a_shallow_offer_is_bargained_and_only_an_agreed_price_is_ordered():
    shop = FakeShop(asking=97.0)  # 3% off: below every target, so whoever wants it bargains
    with httpx.Client(transport=httpx.MockTransport(shop), base_url="http://shop") as c:
        n = N.night(c, 42, 2)
    assert n.taken == 0 and n.bargained + n.walked + n.ignored == n.offers == 3
    assert len(shop.orders) == n.bargained and all(line["pack_price"] < 97.0 for _, line in shop.orders)
