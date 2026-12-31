"""Simulated businesses for the B2B experiment (owner: C, D73). Used by scripts/experiment.py --b2b-compare.

Three made-up businesses register once through the real storefront and a manager account approves them. Each
simulated evening, before the store's last hour, the experiment opens the night window; each business asks for the
B2B agent's offers (the real agent and the real storefront prices) and answers them by fixed rules, seeded by the
seed, the day, the business and the product, so a run can be repeated:

- a product it does not use, more packs than it can use, or one night in seven that it needs nothing: it ignores it;
- an offer at or past its target discount (its own, jittered by up to 5 points per product and night): it takes it;
- otherwise it bargains: it starts at its target price and comes up a third of the way each round, to at most
  5 points short of its target; it takes the store's price as soon as that is within this stretch, else it walks
  away after the last price.

What a business takes it orders at once, so it is a real sale in inventory, like a shopper's. The rules are the
experiment's assumption about buyers, as the simulator's demand rules are about shoppers; results are only as real
as they are.
"""
import math
import random
import uuid
from dataclasses import dataclass

import httpx

STRETCH = 0.05  # how far past its target discount a business will go up
JITTER = 0.05
SKIP_NIGHT = 1 / 7
ROUNDS = 4


@dataclass(frozen=True)
class Buyer:
    key: str  # its account id in the experiment
    name: str
    type: str  # a storefront business type
    wants: tuple[str, ...]  # food categories it uses; () = anything
    target: float  # the discount it hopes for, a fraction
    max_packs: int  # the most packs of one product it can use in a night
    pan: str
    gstin: str


BUYERS = (
    Buyer("exp-cafe", "Experiment Cafe (simulated)", "cafe", ("dairy", "bakery", "produce"), 0.15, 4,
          "AAFCE1234K", "27AAFCE1234K1ZQ"),
    Buyer("exp-hotel", "Experiment Hotel (simulated)", "hotel", ("dairy", "bakery", "produce", "meat"), 0.12, 6,
          "AAFHE5678M", "27AAFHE5678M1ZO"),
    Buyer("exp-grocer", "Experiment Grocer (simulated)", "grocery", (), 0.25, 8, "AAFGE9012P", "27AAFGE9012P1Z0"),
)
MANAGER = {"X-User-Id": "exp-manager", "X-User-Email": "experiment-manager@example.com", "X-User-Role": "manager"}


def headers(b: Buyer) -> dict[str, str]:
    return {"X-User-Id": b.key, "X-User-Email": f"{b.key}@example.com", "X-User-Role": "business"}


@dataclass(frozen=True)
class Plan:
    move: str  # ignore | take | bargain
    target_price: float = 0.0  # what it opens at when it bargains
    ceiling: float = 0.0  # the most it pays a pack


def plan(b: Buyer, deal: dict, category: str | None, seed: int, day: int) -> Plan:
    """What a business does with one offer. `deal` is the storefront's DealView."""
    rng = random.Random(f"{seed}:{day}:{b.key}:{deal['sku']}")
    skip, jitter = rng.random(), rng.uniform(-JITTER, JITTER)
    if (b.wants and category not in b.wants) or deal["packs"] > b.max_packs or skip < SKIP_NIGHT:
        return Plan("ignore")
    target = min(0.9, max(0.0, b.target + jitter))
    start = deal["pack_price"]
    if 1 - deal["asking"] / start >= target - 1e-9:
        return Plan("take")
    return Plan("bargain", float(math.floor(start * (1 - target))), start * (1 - target + STRETCH))


def next_offer(offer: float, asking: float, ceiling: float) -> float:
    """A third of the way up towards the store's price, never past the ceiling."""
    return float(min(math.floor(ceiling), math.ceil(offer + (asking - offer) / 3)))


@dataclass
class Night:
    offers: int = 0
    taken: int = 0
    bargained: int = 0
    walked: int = 0
    ignored: int = 0
    ordered_value: float = 0.0


def _ok(r: httpx.Response) -> dict | list:
    r.raise_for_status()
    return r.json()


def register(c: httpx.Client) -> None:
    """Register and approve the businesses once; they stay across store resets (seed.py keeps businesses)."""
    pdf = b"%PDF-1.4\n% simulated business for the B2B experiment\n"
    for b in BUYERS:
        mine = _ok(c.get("/business/profile", headers=headers(b)))
        if mine and mine["status"] == "approved":
            continue
        if not mine or mine["status"] == "rejected":
            form = {"name": b.name, "contact": "Simulated buyer", "phone": "9876543210", "type": b.type,
                    "id_kind": "pan", "id_number": b.pan, "proof_kind": "gstin", "proof_number": b.gstin}
            _ok(c.post("/business/profile", data=form, headers=headers(b), timeout=120,
                       files={"id_file": ("id.pdf", pdf), "proof_file": ("proof.pdf", pdf)}))
        waiting = [x for x in _ok(c.get("/manage/businesses", headers=MANAGER))
                   if x["email"] == f"{b.key}@example.com" and x["status"] == "waiting"]
        for x in waiting:
            _ok(c.post(f"/manage/businesses/{x['id']}/decision", json={"approve": True}, headers=MANAGER))


def _buy(c: httpx.Client, b: Buyer, deal: dict) -> float:
    order = {"id": str(uuid.uuid4()), "lines": [{"sku": deal["sku"], "packs": deal["packs"],
                                                 "pack_price": deal["asking"], "deal_id": deal["id"]}]}
    r = c.post("/business/orders", json=order, headers=headers(b), timeout=60)
    return float(r.json()["total"]) if r.status_code == 201 else 0.0


def night(c: httpx.Client, seed: int, day: int) -> Night:
    """One night window: every business hears the agent's offers and answers them."""
    out = Night()
    _ok(c.put("/manage/window", json={"slot": "night"}, headers=MANAGER))
    try:
        for b in BUYERS:
            categories = {i["sku"]: i["category"] for i in _ok(c.get("/business/catalogue", headers=headers(b)))}
            for deal in _ok(c.get("/business/offers", headers=headers(b), timeout=60)):
                out.offers += 1
                p = plan(b, deal, categories.get(deal["sku"]), seed, day)
                if p.move == "ignore":
                    out.ignored += 1
                    continue
                if p.move == "take":
                    deal = _ok(c.post(f"/business/deals/{deal['id']}/accept", headers=headers(b)))
                    out.taken += 1
                    out.ordered_value += _buy(c, b, deal)
                    continue
                offer = p.target_price
                for _ in range(ROUNDS):
                    deal = _ok(c.post(f"/business/deals/{deal['id']}/offers", json={"price": offer, "text": ""},
                                      headers=headers(b), timeout=60))
                    if deal["status"] != "open" or deal["asking"] <= p.ceiling:
                        break  # agreed, the last price, or a counter it can live with
                    offer = next_offer(offer, deal["asking"], p.ceiling)
                if deal["status"] in ("open", "final") and deal["asking"] <= p.ceiling:
                    deal = _ok(c.post(f"/business/deals/{deal['id']}/accept", headers=headers(b)))
                if deal["status"] == "agreed":
                    out.bargained += 1
                    out.ordered_value += _buy(c, b, deal)
                else:
                    out.walked += 1
    finally:
        c.put("/manage/window", json={"slot": None}, headers=MANAGER)  # untouched offers now count as ignored
    return out
