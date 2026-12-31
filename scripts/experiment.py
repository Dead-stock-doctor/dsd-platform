"""10-day learning experiment (owner: C): N days with learning off, reset, N days with learning on.

    python scripts/experiment.py --days 10 --seed 42

Before each run the store starts again from day 1 (--reset-cmd, default A's scripts/seed.py --reset) and memory
is cleared, so both runs replay the same days. Each day runs --day-cmd (default A's scripts/run_day.py, with
--no-learning in the off run), then waits until learning's GET /curve has that day's value for the run.
Writes results/curve.json (--out) and prints average regret on days 6-10, on vs off.

    python scripts/experiment.py --b2b-compare --days 10 --seed 42

D73: two learning-on runs of the same days, the second with three simulated businesses answering the B2B agent's
offers each night before the store's last hour (scripts/b2b_night.py). Writes results/b2b.json (--b2b-out) with each
run's daily money (learning's /reports/daily) and the agent's offers, and prints waste and margin side by side.
Needs ENV=dev (learning's reset) and storefront (--storefront).
"""
import argparse
import json
import os
import shlex
import subprocess
import sys
import time
from pathlib import Path

import b2b_night
import httpx

ROOT = Path(__file__).resolve().parents[1]
# run_day.py sets the learning mode itself (on unless --no-learning), so the flag must match the run.
DEFAULT_CMD = "python scripts/run_day.py --day {day} --speed 6000 --manager approve {learning}"
DEFAULT_RESET = "python scripts/seed.py --reset --days 30 --seed {seed}"


def split_cmd(cmd: str) -> list[str]:
    """No shell (cmd.exe mangles forward-slash paths). 'python' means this interpreter; relative exes resolve
    against the repo root, because Windows ignores cwd when it looks up an executable."""
    argv = [a.strip('"') for a in shlex.split(cmd, posix=os.name != "nt")]
    if argv and argv[0] == "python":
        argv[0] = sys.executable
    elif argv:
        for cand in (ROOT / argv[0], ROOT / f"{argv[0]}.exe"):
            if cand.exists():
                argv[0] = str(cand)
                break
    return argv


def post(c: httpx.Client, url: str, body: dict | None = None) -> dict:
    r = c.post(url, json=body)
    r.raise_for_status()
    return r.json()


def wait_for_day(c: httpx.Client, learning: str, field: str, day: int, timeout: float) -> float:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        for p in c.get(f"{learning}/curve").json():
            if p["sim_day"] == day and p[field] is not None:
                return p[field]
        time.sleep(1)
    raise TimeoutError(f"no {field} for day {day} within {timeout}s")


def sh(cmd: str, verbose: bool) -> None:
    try:
        res = subprocess.run(split_cmd(cmd), cwd=ROOT, capture_output=not verbose, text=True)
    except FileNotFoundError:
        sys.exit(f"command not found: {cmd}")
    if res.returncode != 0:
        sys.exit(f"command failed ({cmd}):\n{res.stdout or ''}{res.stderr or ''}")


def run(c: httpx.Client, args, learning_on: bool) -> dict[int, float]:
    field = "regret_on" if learning_on else "regret_off"
    if args.reset_cmd:
        sh(args.reset_cmd.format(seed=args.seed), args.verbose)  # the store starts again from day 1
    post(c, f"{args.memory}/admin/reset")
    post(c, f"{args.learning}/mode", {"learning": learning_on})
    print(f"\n=== learning {'ON' if learning_on else 'OFF'} ===")
    out = {}
    for d in range(1, args.days + 1):
        sh(args.day_cmd.format(day=d, seed=args.seed, learning="" if learning_on else "--no-learning"), args.verbose)
        out[d] = wait_for_day(c, args.learning, field, d, args.timeout)
        print(f"day {d:2d}  regret Rs {out[d]:10.2f}")
    return out


LAST_HOUR = 21  # the store's last selling hour (dsd_common.clock: CLOSE_HOUR - 1); the businesses come before it
TOTALS = ("revenue", "gross_margin", "units_sold", "units_wasted", "waste_value", "markdown_spend")


def totals(daily: list[dict]) -> dict:
    out = {k: round(sum(d[k] for d in daily), 2) for k in TOTALS}
    out["margin_after_waste"] = round(out["gross_margin"] - out["waste_value"], 2)
    return out


def b2b_run(c: httpx.Client, shop: httpx.Client, args, with_businesses: bool) -> dict:
    """One learning-on run from day 1; with businesses, each night's offers come before the last hour."""
    if args.reset_cmd:
        sh(args.reset_cmd.format(seed=args.seed), args.verbose)
    post(c, f"{args.memory}/admin/reset")
    post(c, f"{args.learning}/admin/reset")  # both runs are learning on: each needs its own outcomes
    post(c, f"{args.learning}/mode", {"learning": True})
    print(f"\n=== learning ON, {'WITH' if with_businesses else 'without'} businesses ===")
    if with_businesses:
        b2b_night.register(shop)
    nights = {}
    for d in range(1, args.days + 1):
        cmd = args.day_cmd.format(day=d, seed=args.seed, learning="")
        if with_businesses:
            sh(f"{cmd} --to-hour {LAST_HOUR - 1}", args.verbose)
            n = b2b_night.night(shop, args.seed, d)
            nights[d] = vars(n)
            sh(f"{cmd} --from-hour {LAST_HOUR} --to-hour {LAST_HOUR}", args.verbose)
        else:
            sh(cmd, args.verbose)
        wait_for_day(c, args.learning, "regret_on", d, args.timeout)
        line = f"day {d:2d}"
        if with_businesses:
            n = nights[d]
            line += (f"  offers {n['offers']}: {n['taken']} taken, {n['bargained']} bargained, {n['walked']} walked, "
                     f"{n['ignored']} ignored; ordered Rs {n['ordered_value']:.2f}")
        print(line)
    daily = [r for r in c.get(f"{args.learning}/reports/daily", params={"from": 1, "to": args.days}).json()
             if r["learning_on"]]
    run = {"daily": daily, "totals": totals(daily)}
    if with_businesses:
        run["nights"] = nights
        run["agent_deals"] = shop.get("/manage/agent-deals", headers=b2b_night.MANAGER).json()
    return run


def b2b_compare(args) -> None:
    with httpx.Client(timeout=60) as c, httpx.Client(base_url=args.storefront, timeout=60) as shop:
        without = b2b_run(c, shop, args, with_businesses=False)
        with_ = b2b_run(c, shop, args, with_businesses=True)
    out = ROOT / args.b2b_out
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps({"seed": args.seed, "days": args.days, "buyers": [vars(b) for b in b2b_night.BUYERS],
                               "without": without, "with": with_}, indent=2) + "\n")
    a, b = without["totals"], with_["totals"]
    print(f"\n{'days 1-' + str(args.days):<22}{'without':>12}{'with':>12}{'change':>12}")
    for k in (*TOTALS, "margin_after_waste"):
        print(f"{k:<22}{a[k]:>12,.2f}{b[k]:>12,.2f}{b[k] - a[k]:>+12,.2f}")
    s = with_["agent_deals"]["summary"]
    print(f"\nagent offers: {s['offers']}, bought {s['taken'] + s['bargained']} ({s['bargained']} after bargaining), "
          f"ignored {s['ignored']}, no deal {s['no_deal']}; ordered Rs {s['recovered']:,.2f}")
    print(f"wrote {out.relative_to(ROOT)}  (one run each: learning and shoppers vary from run to run)")


def avg(xs: dict[int, float], lo: int, hi: int) -> float:
    vals = [v for d, v in xs.items() if lo <= d <= hi]
    return sum(vals) / len(vals) if vals else float("nan")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=10)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--day-cmd", default=os.getenv("DAY_CMD", DEFAULT_CMD),
                    help="command per day, run from the repo root; {day}, {seed} and {learning} (empty or "
                         "--no-learning) are substituted")
    ap.add_argument("--reset-cmd", default=os.getenv("RESET_CMD", DEFAULT_RESET),
                    help="command that starts the store again before each run ({seed} substituted); empty to "
                         "skip. The simulator's demand and weather follow its own SIM_SEED: restart it to change")
    ap.add_argument("--learning", default=os.getenv("EXPERIMENT_LEARNING_URL", "http://localhost:8006"))
    ap.add_argument("--memory", default=os.getenv("EXPERIMENT_MEMORY_URL", "http://localhost:8005"))
    ap.add_argument("--timeout", type=float, default=600, help="seconds to wait for each nightly job")
    ap.add_argument("--out", default="results/curve.json", help="where to write the curve, relative to the repo root")
    ap.add_argument("--manager-email", default=os.getenv("DEMO_MANAGER_EMAIL", ""),
                    help="approved_by for the proposals run_day.py approves (passed on as DEMO_MANAGER_EMAIL)")
    ap.add_argument("--b2b-compare", action="store_true",
                    help="D73: learning on without, then with simulated businesses answering the B2B agent's offers")
    ap.add_argument("--storefront", default=os.getenv("EXPERIMENT_STOREFRONT_URL", "http://localhost:8011"))
    ap.add_argument("--b2b-out", default="results/b2b.json", help="where --b2b-compare writes, relative to the repo root")
    ap.add_argument("-v", "--verbose", action="store_true")
    args = ap.parse_args()
    if args.manager_email:  # run_day.py reads it for every day it runs
        os.environ["DEMO_MANAGER_EMAIL"] = args.manager_email
    if args.b2b_compare:
        b2b_compare(args)
        return

    with httpx.Client(timeout=60) as c:
        c.post(f"{args.learning}/admin/reset")  # clear earlier experiments' curve (dev only; ignore if absent)
        off = run(c, args, learning_on=False)
        on = run(c, args, learning_on=True)
        curve = c.get(f"{args.learning}/curve").json()

    out = ROOT / args.out
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps({"seed": args.seed, "days": args.days, "curve": curve}, indent=2) + "\n")

    lo, hi = (6, args.days) if args.days >= 6 else (1, args.days)
    a_off, a_on = avg(off, lo, hi), avg(on, lo, hi)
    print(f"\n{'day':>3}  {'off':>10} {'on':>10}")
    for d in range(1, args.days + 1):
        print(f"{d:3d}  {off[d]:10.2f} {on[d]:10.2f}")
    change = (a_off - a_on) / a_off * 100 if a_off else 0.0
    print(f"\naverage regret, days {lo}-{hi}: off Rs {a_off:.2f}  on Rs {a_on:.2f}  ({change:+.1f}% lower with learning)")
    print(f"wrote {out.relative_to(ROOT)}")
    if not a_on < a_off:
        print("Learning-on is NOT lower. Tune the simulator demand rules, POSTERIOR_STEP "
              "(services/learning/app/maths.py) or LESSON_NUDGE (services/pricing_agent/app/bandit.py).")


if __name__ == "__main__":
    main()
