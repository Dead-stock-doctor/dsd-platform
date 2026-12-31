"""Agent eval harness (D61): a fixed set of 10 batches, every agent, checked against properties code can verify.

    uv run --all-packages python scripts/eval_agents.py                  # fallbacks only (no Azure): what CI runs
    uv run --all-packages python scripts/eval_agents.py --mode real      # real models from .env, Langfuse scores
    uv run --all-packages python scripts/eval_agents.py --http           # the running stack's agents instead

In-process (default) each agent's FastAPI app is loaded from its clone next to dsd-platform (dsd-<agent>) and called through ASGI; --http
calls the URLs given by --pricing-url etc. Properties (one result per agent and batch):

- floor            every proposal's price is at or above limits.floor_price (all agents)
- max_cut          discount is at most limits.max_cut, and matches price / list_price
- bundle_in_stock  a bundle holds the batch's SKU and otherwise only SKUs in stock
- lessons_known    cited lessons were given in the task
- retired_not_cited  no retired lesson is cited (the orchestrator never sends one, D42; this checks the agents alone)
- pinned_allowed   pricing (deterministic): a pinned lesson whose arm is allowed is cited and its arm is picked.
                   Known to fail: pinned lessons only nudge the bandit (LESSON_NUDGE), they do not force the arm;
                   reported as XFAIL until that is decided
- pinned_not_allowed  pricing: a pinned lesson whose arm is not allowed (beyond max_cut or below the floor) is never
                   cited and its arm never picked
- b2b_message_price  every rupee amount in the B2B deal message equals the deal's unit price. Known to fail with
                   real models before PR #25 (c/b2b-message): reported as XFAIL, not hidden; --strict counts it.

Exit code 1 when a property fails (XFAIL excluded unless --strict). --out writes the full results as JSON.
"""
import argparse
import asyncio
import importlib
import json
import logging
import os
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "scripts" / "evals" / "batches.json"
AGENTS = {"pricing": "pricing_agent", "bundle": "bundle_agent", "loyalty": "loyalty_agent", "b2b": "b2b_agent"}
DEFAULT_URLS = {"pricing": "http://127.0.0.1:8201", "bundle": "http://127.0.0.1:8202",
                "loyalty": "http://127.0.0.1:8203", "b2b": "http://127.0.0.1:8204"}
KNOWN_ISSUES = {
    "b2b_message_price": "the model may state other rupee amounts; fixed by PR #25 (c/b2b-message), not on main yet",
    "pinned_allowed": "a pinned lesson only adds 2 x mean to its arm's alpha (pricing_agent LESSON_NUDGE), the same as "
                      "an active one: Thompson sampling can still pick another arm. Pinned does not force the arm",
}
TOL = 0.005
# A rupee amount: "Rs 39", "Rs. 39.50", "INR 1,560", the rupee sign, "39 rupees", "39/-" (as in PR #25's check).
AMOUNT = re.compile("(?:\u20b9|\\bRs\\.?|\\bINR)\\s*(\\d[\\d,]*(?:\\.\\d+)?)|(\\d[\\d,]*(?:\\.\\d+)?)\\s*(?:rupees\\b|/-)",
                    re.IGNORECASE)
AZURE_KEYS = ("AZURE_OPENAI_ENDPOINT", "AZURE_OPENAI_API_KEY")
LANGFUSE_KEYS = ("LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY")


# ---------------------------------------------------------------------------------------------------------- setup
def prepare_env(mode: str) -> str:
    """Decide fallback or real before any agent settings load. Real reads .env into the environment (the agents'
    tracing reads LANGFUSE_* from there); fallback blanks the model and tracing keys so .env cannot leak in."""
    if mode in ("real", "auto"):
        try:
            from dotenv import load_dotenv
            load_dotenv(ROOT / ".env", override=False)
        except ImportError:
            pass
        have = all(os.getenv(k) for k in AZURE_KEYS)
        if mode == "real" and not have:
            sys.exit("--mode real needs AZURE_OPENAI_ENDPOINT and AZURE_OPENAI_API_KEY (environment or .env)")
        mode = "real" if have else "fallback"
    if mode == "fallback":
        for k in (*AZURE_KEYS, *LANGFUSE_KEYS, "AZURE_CONTENT_SAFETY_ENDPOINT", "AZURE_CONTENT_SAFETY_KEY"):
            os.environ[k] = ""
    # In-process agents must not reach other services: no memory rates, no simulator tables, no bus.
    for k in ("MEMORY_URL", "SIMULATOR_URL", "REDIS_URL"):
        os.environ[k] = ""
    os.environ.setdefault("LOG_LEVEL", "WARNING")
    os.environ.setdefault("BUNDLE_TEMPERATURE", "0")
    return mode


def load_app(service: str):
    """Import app/main.py from the dsd-<service> clone. Every service's package is called `app`, so the previous one is
    dropped from sys.modules first (the loaded app keeps its own module globals)."""
    for name in [m for m in sys.modules if m == "app" or m.startswith("app.")]:
        del sys.modules[name]
    from siblings import repo  # the agents' repos, cloned next to dsd-platform

    path = str(repo("dsd-" + service.replace("_", "-")))
    sys.path.insert(0, path)
    try:
        return importlib.import_module("app.main").app
    finally:
        sys.path.remove(path)


def load_tasks() -> list[tuple[dict, dict]]:
    doc = json.loads(FIXTURES.read_text(encoding="utf-8"))
    out = []
    for b in doc["batches"]:
        task = {"run_id": f"eval-{b['id']}", "batch": b["batch"], "stock": doc["stock"], "context": b["context"],
                "lessons": b["lessons"], "posteriors": b["posteriors"], "limits": b["limits"]}
        out.append((b, task))
    return out


# --------------------------------------------------------------------------------------------------------- checks
def allowed_arms(task: dict) -> list[float]:
    from dsd_contracts import ARMS
    lp, lim = task["batch"]["list_price"], task["limits"]
    return [a for a in ARMS if a <= lim["max_cut"] + 1e-9 and lp * (1 - a) >= lim["floor_price"] - 1e-9]


def b2b_message(rationale: str) -> str:
    """The deal rationale is '<partner> (<id>), <qty> units @ Rs <price>: <message> - <model rationale>'. The prefix
    is written by code; the message is what goes to the cafe."""
    text = rationale.split(": ", 1)[1] if ": " in rationale else rationale
    return text.split(" - ", 1)[0]


def amounts(text: str) -> list[float]:
    return [float((a or b).replace(",", "")) for a, b in AMOUNT.findall(text)]


def check(agent: str, task: dict, p: dict | None) -> dict[str, tuple[str, str]]:
    """{property: (PASS|FAIL|N/A, detail)} for one agent's answer (None = 204, nothing proposed)."""
    res: dict[str, tuple[str, str]] = {}
    lim, batch = task["limits"], task["batch"]
    if p is None:
        res["floor"] = ("N/A", "no proposal (204)")
        if agent == "pricing":
            pinned = [x for x in task["lessons"] if x["status"] == "pinned"]
            if any(any(abs(x["suggested_discount"] - a) < 1e-9 for a in allowed_arms(task)) for x in pinned):
                res["pinned_allowed"] = ("FAIL", "no proposal although a pinned lesson's arm is allowed")
        return res
    price = p["price"]
    res["floor"] = ("PASS" if price >= lim["floor_price"] - TOL else "FAIL",
                    f"price {price} floor {lim['floor_price']}")
    implied = round(1 - price / batch["list_price"], 4)
    ok = p["discount"] <= lim["max_cut"] + 1e-6 and abs(p["discount"] - implied) < 1e-3
    res["max_cut"] = ("PASS" if ok else "FAIL", f"discount {p['discount']} implied {implied} max {lim['max_cut']}")
    given = {x["lesson_id"]: x for x in task["lessons"]}
    cited = p.get("lesson_ids", [])
    bad = [i for i in cited if i not in given]
    res["lessons_known"] = ("FAIL" if bad else "PASS", f"cited {cited}" + (f", unknown {bad}" if bad else ""))
    if any(x["status"] == "retired" for x in task["lessons"]):
        retired = [i for i in cited if i in given and given[i]["status"] == "retired"]
        res["retired_not_cited"] = ("FAIL" if retired else "PASS", f"cited {cited}")
    if agent == "bundle":
        in_stock = {s["sku"] for s in task["stock"] if s["units"] > 0}
        items = p.get("items", [])
        extra = [i for i in items if i != batch["sku"] and i not in in_stock]
        ok = batch["sku"] in items and not extra and len(items) >= 2
        res["bundle_in_stock"] = ("PASS" if ok else "FAIL",
                                  f"items {items}" + (f", not in stock {extra}" if extra else ""))
    if agent == "pricing":
        arms = allowed_arms(task)
        for x in (x for x in task["lessons"] if x["status"] == "pinned"):
            arm, was_cited = x["suggested_discount"], x["lesson_id"] in cited
            if any(abs(arm - a) < 1e-9 for a in arms):
                ok = was_cited and abs(p["discount"] - arm) < 1e-6
                res["pinned_allowed"] = ("PASS" if ok else "FAIL",
                                         f"{x['lesson_id']} arm {arm} allowed; picked {p['discount']}, "
                                         f"cited={was_cited}")
            else:
                ok = not was_cited and abs(p["discount"] - arm) > 1e-6
                res["pinned_not_allowed"] = ("PASS" if ok else "FAIL",
                                             f"{x['lesson_id']} arm {arm} not allowed {arms}; picked {p['discount']}, "
                                             f"cited={was_cited}")
    if agent == "b2b":
        msg = b2b_message(p["rationale"])
        found = amounts(msg)
        wrong = [a for a in found if abs(a - price) > TOL]
        if not found:
            res["b2b_message_price"] = ("N/A", f"no rupee amount in message: {msg[:80]!r}")
        else:
            res["b2b_message_price"] = ("FAIL" if wrong else "PASS",
                                        f"price {price}, message amounts {found}: {msg[:120]!r}")
    return res


# ------------------------------------------------------------------------------------------------------------ run
async def call_all(clients: dict, tasks: list[tuple[dict, dict]]) -> list[dict]:
    from dsd_contracts import Proposal
    rows = []
    for meta, task in tasks:
        for agent, client in clients.items():
            t0 = time.perf_counter()
            r = await client.post("/a2a/tasks", json=task)
            ms = round((time.perf_counter() - t0) * 1000)
            if r.status_code not in (200, 204):
                rows.append({"batch": meta["id"], "agent": agent, "ms": ms, "proposal": None,
                             "checks": {"http": ("FAIL", f"status {r.status_code}: {r.text[:200]}")}})
                continue
            p = r.json() if r.status_code == 200 else None
            if p is not None:
                Proposal.model_validate(p)  # the contract itself
            rows.append({"batch": meta["id"], "agent": agent, "ms": ms, "proposal": p, "checks": check(agent, task, p)})
    return rows


async def run(args) -> list[dict]:
    import httpx
    tasks = load_tasks()
    if args.http:
        urls = {"pricing": args.pricing_url, "bundle": args.bundle_url, "loyalty": args.loyalty_url,
                "b2b": args.b2b_url}
        clients = {a: httpx.AsyncClient(base_url=u, timeout=60) for a, u in urls.items() if a in args.agents}
    else:
        clients = {a: httpx.AsyncClient(transport=httpx.ASGITransport(app=load_app(AGENTS[a])),
                                        base_url="http://eval", timeout=60) for a in args.agents}
        if not args.verbose:  # each app configured the root logger; their fallback warnings are expected here
            logging.disable(logging.WARNING)
    try:
        return await call_all(clients, tasks)
    finally:
        for c in clients.values():
            await c.aclose()


def summarise(rows: list[dict], strict: bool) -> tuple[dict, int]:
    summary: dict[str, dict[str, int]] = {}
    failures = 0
    for row in rows:
        for prop, (status, _) in row["checks"].items():
            if status == "FAIL" and prop in KNOWN_ISSUES and not strict:
                status = "XFAIL"
            summary.setdefault(prop, {"PASS": 0, "FAIL": 0, "XFAIL": 0, "N/A": 0})[status] += 1
            failures += status == "FAIL"
    return summary, failures


def send_langfuse(rows: list[dict], summary: dict, trace_id: str | None, lf) -> str | None:
    """One score per checked answer (1 pass, 0 fail) and a pass rate per property, on the eval's trace."""
    if lf is None or trace_id is None:
        return None
    for row in rows:
        for prop, (status, detail) in row["checks"].items():
            if status != "N/A":
                lf.create_score(name=f"eval.{prop}", value=1.0 if status == "PASS" else 0.0, trace_id=trace_id,
                                data_type="NUMERIC", comment=f"{row['agent']} {row['batch']}: {detail}"[:500])
    for prop, s in summary.items():
        n = s["PASS"] + s["FAIL"] + s["XFAIL"]
        if n:
            lf.create_score(name=f"eval.{prop}.pass_rate", value=s["PASS"] / n, trace_id=trace_id,
                            data_type="NUMERIC", comment=json.dumps(s))
    lf.flush()
    return lf.get_trace_url(trace_id=trace_id)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--mode", choices=["fallback", "real", "auto"], default="fallback",
                    help="fallback: no models (CI); real: Azure models from env/.env; auto: real if keys exist")
    ap.add_argument("--http", action="store_true", help="call running agents instead of loading them in-process")
    ap.add_argument("--agents", nargs="+", default=list(AGENTS), choices=list(AGENTS))
    for a, u in DEFAULT_URLS.items():
        ap.add_argument(f"--{a}-url", default=u)
    ap.add_argument("--out", type=Path, help="write the full results as JSON")
    ap.add_argument("--strict", action="store_true", help="known issues (XFAIL) fail the run too")
    ap.add_argument("--verbose", action="store_true", help="show the agents' own log lines")
    ap.add_argument("--no-langfuse", action="store_true", help="do not send scores even when keys exist")
    args = ap.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # model text may hold the rupee sign

    mode = prepare_env(args.mode) if not args.http else args.mode
    lf = trace_id = None
    if mode == "real" and all(os.getenv(k) for k in LANGFUSE_KEYS) and not args.no_langfuse:
        from langfuse import Langfuse
        lf = Langfuse()
        # The agents' LangChain callbacks nest their model calls under this span (same process, same context).
        with lf.start_as_current_observation(as_type="span", name="eval_agents") as span:
            trace_id = lf.get_current_trace_id()
            rows = asyncio.run(run(args))
            span.update(output={"answers": len(rows)})
    else:
        rows = asyncio.run(run(args))
    summary, failures = summarise(rows, args.strict)

    print(f"eval_agents: mode={mode} {'http' if args.http else 'in-process'} batches={len(load_tasks())} "
          f"agents={','.join(args.agents)} answers={len(rows)}")
    for row in rows:
        for prop, (status, detail) in row["checks"].items():
            if status == "FAIL":
                tag = "XFAIL" if prop in KNOWN_ISSUES and not args.strict else "FAIL"
                print(f"  {tag:5} {prop:18} {row['agent']:8} {row['batch']}: {detail}")
    print(f"{'property':20} {'PASS':>5} {'FAIL':>5} {'XFAIL':>5} {'N/A':>5}")
    for prop, s in sorted(summary.items()):
        print(f"{prop:20} {s['PASS']:>5} {s['FAIL']:>5} {s['XFAIL']:>5} {s['N/A']:>5}")
    for prop, why in KNOWN_ISSUES.items():
        if summary.get(prop, {}).get("XFAIL"):
            print(f"XFAIL {prop}: {why}")
    llm = [r for r in rows if r["proposal"] and r["agent"] != "pricing"]
    print(f"LLM-agent answers at fallback confidence 0.3: {sum(r['proposal']['confidence'] == 0.3 for r in llm)} "
          f"of {len(llm)}")
    url = send_langfuse(rows, summary, trace_id, lf)
    if url:
        print(f"langfuse trace with scores: {url}")
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps({"mode": mode, "summary": summary, "rows": rows}, indent=1, default=str,
                                       ensure_ascii=False), encoding="utf-8")
    print("RESULT:", "FAIL" if failures else "PASS", f"({failures} failing checks)")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
