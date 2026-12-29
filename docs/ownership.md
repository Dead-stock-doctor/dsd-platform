# Ownership

| Person | Role | Owns | Reviewer |
|---|---|---|---|
| A | Data and store | `libs/dsd_common/`, `services/simulator/`, `services/inventory/` (+ Watchdog worker), `docker-compose.yml`, `infra/`, `scripts/seed.py`, `scripts/run_day.py` | C |
| B | Orchestration and web | `contracts/`, `services/orchestrator/`, `services/domain_mcp/`, `services/pos_esl_mcp/`, `services/outreach_mcp/`, `services/auth/`, `services/storefront/`, `web/` | A |
| C | AI and learning | `services/pricing_agent/`, `services/bundle_agent/`, `services/memory/`, `services/learning/`, `services/loyalty_agent/`, `services/b2b_agent/`, `scripts/experiment.py` | B |

**Shared** (all three, changes by agreement): `docs/spec/`, `README.md`, `.env.example`, `CLAUDE.md`, `.github/`.

## Changing someone else's folder

1. Don't edit it yourself. Open an issue or message the owner with the exact change and why (a payload, an endpoint, a field).
2. If it touches `contracts/`: add an entry to `docs/spec/06-decisions.md` in the same PR, run `make schemas`, and get B's approval.
3. The owner makes the change (or approves your PR to their folder) and the reviewer above signs off.
4. Shared files: open a PR and get a thumbs-up from both other people.
