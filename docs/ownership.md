# Ownership

One repo per service in [dead-stock-doctor](https://github.com/dead-stock-doctor); each repo's `CODEOWNERS` names the owning team.

| Person | Role | Team | Repos | Reviewer |
|---|---|---|---|---|
| A | Data and store | `team-data` | dsd-common, dsd-simulator, dsd-inventory (+ Watchdog worker), dsd-context, dsd-platform (`docker-compose.yml`, `compose.dev.yml`, `infra/`, `scripts/seed.py`, `scripts/run_day.py`, `scripts/demo_snapshot.py`, `demo/`) | C |
| B | Orchestration and web | `team-orchestration` | dsd-contracts, dsd-orchestrator, dsd-domain-mcp, dsd-pos-esl-mcp, dsd-outreach-mcp, dsd-auth, dsd-storefront, dsd-web | A |
| C | AI and learning | `team-ai` | dsd-pricing-agent, dsd-bundle-agent, dsd-loyalty-agent, dsd-b2b-agent, dsd-memory, dsd-learning; in dsd-platform `scripts/experiment.py`, `scripts/b2b_night.py`, `scripts/eval_agents.py`, `results/` | B |

**Shared** (all three, changes by agreement): in dsd-platform `docs/spec/`, `docs/ownership.md`, `README.md`,
`.env.example`, `CLAUDE.md`; and the org-wide CI in `dead-stock-doctor/.github`.

## Changing someone else's repo

1. Don't push to it yourself. Open an issue or message the owner with the exact change and why (a payload, an endpoint, a field).
2. If it touches dsd-contracts: add an entry to `docs/spec/06-decisions.md` here in the same change, re-export
   `schemas/` in dsd-contracts, tag a new version, and get B's approval.
3. The owner makes the change (or approves your PR to their repo) and the reviewer above signs off.
4. Shared files: open a PR and get a thumbs-up from both other people.
