"""Run simulated days hour by hour, letting the Watchdog and the orchestrator react in between. Owner: A.

    uv run python scripts/run_day.py --day 1                        # one hour per second
    uv run python scripts/run_day.py --day 1 --to-hour 12           # just the morning
    uv run python scripts/run_day.py --day 1 --manager wait         # hold the clock until the queue is empty
    uv run python scripts/run_day.py --day 1 --days 10 --speed 6000 --manager approve --no-learning
    uv run python scripts/run_day.py --day 1 --seed 42              # ERASE the store, then run day 1

An hour starts only when the previous one has been dealt with, so a high --speed never outruns the services.
"""
import argparse
import asyncio
import os
import sys
import time
from pathlib import Path

import httpx

from dsd_common import bus, clock, hostenv
from dsd_common.clock import CLOSE_HOUR, OPEN_HOUR, SimNow
from dsd_common.redis_client import close_redis, get_redis
from dsd_contracts import EventType, from_stream, payload_of, stream_name

ROOT = Path(__file__).resolve().parents[1]
SHELF_ACTIONS = ("markdown", "bundle")
MANAGER = "run-day@localhost"
TRIES, RETRY_WAIT = 5, 2.0  # an hour the simulator could not finish (503) is safe to repeat


class DayFailed(RuntimeError):
    pass


async def latest(event_type: EventType, count: int = 200) -> list:
    """Payloads of the newest events of a type, newest first."""
    return [payload_of(from_stream(fields)) for _, fields in
            await get_redis().xrevrange(stream_name(event_type), count=count)]


class Runner:
    def __init__(self, http: httpx.AsyncClient, *, speed: float, manager: str, react_timeout: float,
                 learn_timeout: float, manager_email: str = MANAGER):
        self.http, self.speed, self.manager, self.manager_email = http, speed, manager, manager_email
        self.react_timeout, self.learn_timeout = react_timeout, learn_timeout
        self.simulator, self.inventory = os.environ["SIMULATOR_URL"], os.environ["INVENTORY_URL"]

    async def get(self, url: str, **params) -> list[dict]:
        r = await self.http.get(url, params=params)
        r.raise_for_status()
        return r.json()

    async def run_day(self, day: int, first: int = OPEN_HOUR, last: int = CLOSE_HOUR - 1) -> None:
        ctx = await self.get(f"{self.simulator}/day/{day}/context")
        print(f"\nDay {day}: {ctx['weather']}, event {ctx['event'] or 'none'}, "
              f"{'payday' if ctx['is_payday'] else 'no payday'}")
        for hour in range(first, last + 1):
            started = time.monotonic()
            r = await self.sell(day, hour)
            print(f"  {hour:02d}:00  sold {r.json()['sales']:3d}")
            if not await clock.wait_followed("watchdog", timeout=30):
                raise DayFailed("the watchdog did not react within 30 s; is it running?")
            await self.react(SimNow(day, hour + 1))
            await asyncio.sleep(max(0.0, 60 / self.speed - (time.monotonic() - started)))
        if last >= CLOSE_HOUR - 1:
            await self.finish(day)

    async def sell(self, day: int, hour: int) -> httpx.Response:
        for attempt in range(1, TRIES + 1):
            r = await self.http.post(f"{self.simulator}/day/{day}/hour/{hour}")
            if r.status_code != 503 or attempt == TRIES:
                break
            print(f"  {hour:02d}:00  {r.text}; try {attempt + 1} of {TRIES} in {RETRY_WAIT:g} s")
            await asyncio.sleep(RETRY_WAIT)
        if r.is_error:
            raise DayFailed(f"hour {hour}: simulator answered {r.status_code} {r.text}")
        return r

    async def react(self, now: SimNow) -> None:
        """Wait until the checkpoint of this hour, if there is one, has become decisions and labels."""
        due = next((c for c in await latest("checkpoint.due", 1) if (c.sim_day, c.sim_hour) == (now.day, now.hour)),
                   None)
        if due is not None:
            print(f"         watchdog: {due.at_risk_units} units at risk in {', '.join(due.batch_ids)}")
            if await get_redis().xinfo_groups(stream_name("checkpoint.due")):
                await self.decisions(due)
            else:
                print("         nobody consumes checkpoint.due yet; prices stay")
        if self.manager != "none":
            await self.approvals()
        if not await bus.wait_idle(["price.approved"], timeout=self.react_timeout):
            print("         approved prices are still waiting for the orchestrator")

    async def decisions(self, due) -> None:
        # The orchestrator acknowledges a checkpoint before its runs finish, so look for what they leave behind.
        # An agent may also have nothing to propose; the timeout covers that.
        deadline = time.monotonic() + self.react_timeout
        waiting, shown = set(due.batch_ids), set()
        while waiting and time.monotonic() < deadline:
            mine = {p["batch_id"]: p for p in await self.get(f"{self.inventory}/proposals")
                    if (p["sim_day"], p["sim_hour"]) == (due.sim_day, due.sim_hour)}
            labels = {x["batch_id"]: x["price"] for x in await self.get(f"{self.simulator}/labels")}
            for batch_id in sorted(waiting & set(mine)):
                p = mine[batch_id]
                if batch_id not in shown:
                    shown.add(batch_id)
                    print(f"         {p['agent']}: {batch_id} at {p['price']} ({p['status']})"
                          + (f", lessons {', '.join(p['lesson_ids'])}" if p["lesson_ids"] else ""))
                on_shelf = p["status"] != "auto" or p["action"] not in SHELF_ACTIONS or p["price"] is None
                if on_shelf or labels.get(batch_id) == p["price"]:
                    waiting.discard(batch_id)
            if waiting:
                await asyncio.sleep(0.1)
        if waiting:
            print(f"         no decision within {self.react_timeout:g} s for {', '.join(sorted(waiting))}")

    async def approvals(self) -> None:
        told = False
        while pending := await self.get(f"{self.inventory}/proposals", status="pending"):
            if self.manager == "wait":
                if not told:
                    print(f"         waiting for the manager: {len(pending)} to approve on http://localhost:5173")
                told = True
                await asyncio.sleep(1)
                continue
            for p in pending:
                r = await self.http.post(f"{self.inventory}/proposals/{p['proposal_id']}/approve", json={},
                                         headers={"X-User-Email": self.manager_email})
                if r.is_error:
                    print(f"         {p['proposal_id']} not approved: {r.status_code} {r.text}")
            return

    async def finish(self, day: int) -> None:
        if day not in {c.sim_day for c in await latest("day.closed")}:
            raise DayFailed(f"day {day} has no day.closed event")
        outcomes = [o for o in await latest("outcome.recorded") if o.sim_day == day]
        print(f"  day.closed, {len(outcomes)} outcomes")
        print(f"  {'batch':<16}{'sold':>5}{'wasted':>8}{'revenue':>10}  actions")
        for o in sorted(outcomes, key=lambda o: o.batch_id):
            cuts = ", ".join(f"{a.discount or 0:.0%} at {a.sim_hour}:00 ({a.tier})" for a in o.actions)
            print(f"  {o.batch_id:<16}{o.units_sold:>5}{o.units_wasted:>8}{o.revenue:>10.2f}  {cuts or '-'}")
        # Learning works at night: the next day must start with its lessons.
        if not await bus.wait_idle(["outcome.recorded", "day.closed"], timeout=self.learn_timeout):
            print(f"  learning has not finished within {self.learn_timeout:g} s")


async def set_learning(http: httpx.AsyncClient, on: bool) -> None:
    try:
        (await http.post(f"{os.environ['LEARNING_URL']}/mode", json={"learning": on})).raise_for_status()
    except httpx.HTTPError as e:  # running on would mix up the experiment's two halves
        raise DayFailed(f"learning mode not set: {e or type(e).__name__}") from e
    print(f"learning {'on' if on else 'off'}")


async def restock(seed: int) -> None:
    if seed != int(os.environ["SIM_SEED"]):
        print(f"note: the shoppers follow the simulator's own SIM_SEED ({os.environ['SIM_SEED']}), not {seed}")
    p = await asyncio.create_subprocess_exec(sys.executable, str(ROOT / "scripts" / "seed.py"), "--reset", "--seed",
                                             str(seed))
    if await p.wait():
        raise DayFailed("the store could not be restocked")


async def main() -> None:
    p = argparse.ArgumentParser(description="Run simulated days hour by hour.")
    p.add_argument("--day", type=int, required=True, help="first day to run")
    p.add_argument("--days", type=int, default=1, help="how many days in a row (default 1)")
    p.add_argument("--speed", type=float, default=60, help="simulated minutes per second (60: one hour per second)")
    p.add_argument("--from-hour", type=int, default=OPEN_HOUR, help="first hour to simulate")
    p.add_argument("--to-hour", type=int, default=CLOSE_HOUR - 1, help="last hour to simulate; earlier than "
                                                                       f"{CLOSE_HOUR - 1} leaves the day open")
    p.add_argument("--seed", type=int, help="with --day 1: ERASE the store and restock it with this seed first. "
                                            "Later days carry on with the same store")
    p.add_argument("--learning", action=argparse.BooleanOptionalAction,
                   help="switch learning on or off first (POST /mode); by default its mode is left alone")
    p.add_argument("--manager", choices=["none", "wait", "approve"], default="none",
                   help="pending proposals: leave them, hold the clock for a person, or approve as proposed")
    p.add_argument("--manager-email", default=os.getenv("DEMO_MANAGER_EMAIL") or MANAGER,
                   help=f"who --manager approve records as approved_by (default DEMO_MANAGER_EMAIL, else {MANAGER})")
    p.add_argument("--react-timeout", type=float, default=30, help="seconds to wait for decisions each hour")
    p.add_argument("--learn-timeout", type=float, default=180, help="seconds to wait for learning each night")
    args = p.parse_args()
    if args.speed <= 0 or args.day < 1 or not OPEN_HOUR <= args.from_hour <= args.to_hour < CLOSE_HOUR:
        p.error(f"speed and day must be positive, and hours in order within {OPEN_HOUR}..{CLOSE_HOUR - 1}")

    hostenv.load(ROOT)
    async with httpx.AsyncClient(timeout=60) as http:
        try:
            if args.seed is not None and args.day == 1:
                await restock(args.seed)
            if args.learning is not None:
                await set_learning(http, args.learning)
            runner = Runner(http, speed=args.speed, manager=args.manager, react_timeout=args.react_timeout,
                            learn_timeout=args.learn_timeout, manager_email=args.manager_email)
            for day in range(args.day, args.day + args.days):
                await runner.run_day(day, args.from_hour, args.to_hour)
        except (DayFailed, httpx.HTTPError) as e:
            raise SystemExit(f"stopped: {e or type(e).__name__}") from e
        finally:
            await close_redis()


if __name__ == "__main__":
    asyncio.run(main())
