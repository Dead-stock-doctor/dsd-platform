# Demo script (about 12 minutes)

A click-by-click script for presenting Dead Stock Doctor, with what to say at each step and what to do if a step
fails. It was rehearsed end to end on 2026-12-31 from a fresh `make clone-all` (services and platform at v1.1.0, dsd-contracts and dsd-common at v1.0.0). The numbers
below are the ones that run produced; yours will differ in the live part, because the agents and shoppers vary from
run to run.

## Before you start (10 minutes before)

```bash
cd dsd-platform
make up PROFILES="--profile stretch --profile observability"   # or make up-dev to build from your clones
curl -s localhost:8004/health && curl -s localhost:8002/health  # simulator, inventory: {"status":"ok"}
uv run python scripts/seed.py --load-demo                       # the recorded seed-42 run: curve, lessons, reports
```

- Open http://localhost:5173 and sign in with your allow-listed Google account (a manager). Keep a second tab on
  http://localhost:3000 (Grafana, "Overview" dashboard) if you want to show the system running.
- **The machine reboots at 23:30** (Windows task `\Scheduled Reboot - 11.30PM`). If you are presenting near then, see
  the end of this file.
- Close other heavy apps: the stack with `stretch` and `observability` needs about 4 GB.

## Part 1: the guided tour (`/demo`), 6 minutes

Open **http://localhost:5173/demo**. Use → / ← (or Next / Previous). Each step has a "What to look at" link to the real page.

| Step | Click | Say |
|---|---|---|
| 1 Start of day | `/demo?step=1` | "A simulated grocery opens with batches of perishable food. Each batch has a list price, a cost, and hours left before it expires." |
| 2 Watchdog | → | "The Watchdog checks every batch against the hours it has left and flags those that won't sell at today's price. These are the batches closest to expiry." |
| 3 Agents propose | → | "Several agents answer. The shelf-price agent is a Thompson-sampling bandit; the bundle, loyalty and B2B agents are language models. **Agents only propose**: none of them can change a price." |
| 4 Guardrails decide | → | "Plain code decides. Small cuts go through automatically, bigger ones wait for a manager. A price below the floor is refused, and one below cost needs explicit confirmation." |
| 5 Manager approval | → then click **Today's prices** | "The manager approves or types a different price, and the shelf label changes at once. In our run, B-MILK-001 went from ₹60 to ₹42." |
| 6 Sale revokes offer | → | "When a sale sells a batch out, every open offer for it is withdrawn, so nobody is promised stock that is gone. We measured it at 0.2 s after the sale." |
| 7 Nightly lesson | → then **Lessons** | "At 22:00 the day closes. Learning replays every batch at every discount, measures the money each price missed (regret) and a critic writes lessons. The manager pins the ones they trust." |
| 8 Day 2 | → | "The next day, agents look up matching lessons and cite them, so you can see why a price was chosen. In our rehearsal, 12 of 27 day-2 proposals cited a pinned lesson." |
| 9 Learning curve | → then **Learning curve** | "Over ten days, regret with learning on falls below the same days with learning off. In the recorded seed-42 run, days 6–10 averaged ₹465 off against ₹246.80 on. Across five seeds the effect is smaller and varies; see docs/results.md." |

## Part 2: live, 5 minutes (optional)

1. Terminal: `uv run python scripts/seed.py --reset --seed 42` then
   `uv run python scripts/run_day.py --day 1 --manager wait`.
   Say: "This runs day 1 at one simulated hour per second, and holds the clock while proposals wait for me."
2. **Today's prices**: wait until a shelf-price proposal for milk appears (around 12:00 simulated). Click **Approve**.
   Show the label change. Try a price below the floor first, to show the refusal message.
3. **Offers**: point at the badge **"Prompt Shields: off in this demo build (no key)"**. Say: "Café and buyer
   messages are data, never instructions. With a Content Safety key, Azure Prompt Shields also screens them; this
   build has no key, and the page says so instead of pretending."
4. After 22:00: **Lessons**: pin one lesson. Then `uv run python scripts/run_day.py --day 2 --manager approve` and
   show a proposal whose rationale cites it.

## Part 3: close, 1 minute

- "Twenty repos, one per service, each with its own CI and image; `dsd-platform` runs it all with one command."
- Known limitations (say them yourself before anyone asks): Redis Streams instead of Service Bus, Compose instead
  of AKS, nginx instead of API Management, no Terraform, Prompt Shields off, and results from simulation.

## If a step fails

| Problem | Do this |
|---|---|
| `/demo` steps say "No live data yet" | `uv run python scripts/seed.py --load-demo`, then reload. It replaces the store's data with the recorded run in seconds. |
| A page shows a load error | `docker compose ps`; restart the one service: `docker compose restart <service>`. The page retries by itself. |
| Sign-in fails | Check that your email is in `ALLOWED_EMAILS` in `.env`, or sign in with email and password (new staff start as viewers). |
| No milk proposal appears in Part 2 | The agents vary between runs. Approve whichever shelf-price proposal is waiting; the mechanism is the same. |
| The model is slow or Azure fails | Agents and the critic fall back to rules automatically; say so. Or skip Part 2 and stay on `/demo` with the snapshot. |
| The nightly job seems stuck | `run_day.py` waits for it (up to 10 minutes). Meanwhile show the Learning curve from the snapshot. |
| Offers page has no offers | Offers need `--profile stretch` (loyalty and B2B agents). Skip that step. |
| The machine is about to reboot (23:30) | In an administrator PowerShell, before 23:30: `Disable-ScheduledTask -TaskName "Scheduled Reboot - 11.30PM"` (turn it back on later with `Enable-ScheduledTask -TaskName "Scheduled Reboot - 11.30PM"`). If it fires anyway, `shutdown /a` within 59 s cancels it. |
