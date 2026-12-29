# 01 · Runtime flow

1. The **simulator** sells each sim-hour, sending sales to inventory (`POST /sales`).
2. The **Watchdog** publishes `checkpoint.due` for at-risk batches.
3. The **orchestrator** builds the `AgentTask` once through **domain_mcp** (batch, stock, context, lessons,
   posteriors, limits) and calls the agents (`POST /a2a/tasks`).
4. **Guardrails** pick a proposal, clamp it and decide the tier:
   - **auto:** `POST /proposals` with status `auto` (inventory updates `batch.price` at once), then the label
     through **pos_esl_mcp** `set_price` (`POST /labels` on the simulator);
   - **manager:** `price.proposed` → manager approves in the web app (`POST /proposals/{id}/approve`) →
     `price.approved` → pos_esl_mcp `set_price`.
   - Offers and deals go out through **outreach_mcp** once approved; every call is keyed and a repeat is a no-op (D59).
5. The **Watchdog** closes the day (`day.closed`) and **inventory** publishes `outcome.recorded` per batch.
6. **learning** replays every arm, computes regret, critiques the worst batches, curates lessons into memory
   and updates posteriors.
7. The next day's `AgentTask`s carry the lessons and posteriors.

```mermaid
sequenceDiagram
    autonumber
    participant SIM as simulator
    participant INV as inventory
    participant WD as watchdog
    participant ORC as orchestrator
    participant MCP as domain_mcp
    participant POS as pos_esl_mcp
    participant AG as agents
    participant MGR as manager (web)
    participant LRN as learning
    participant MEM as memory

    SIM->>INV: POST /sales (each sim-hour)
    WD-->>ORC: checkpoint.due
    ORC->>MCP: get_at_risk_batches, get_stock, get_day_context, get_lessons, get_posteriors
    ORC->>AG: POST /a2a/tasks (AgentTask)
    AG-->>ORC: Proposal | 204
    alt auto tier
        ORC->>INV: POST /proposals (status auto)
        ORC->>POS: set_price (key run:batch:shelf:label)
        POS->>SIM: POST /labels
    else manager tier
        ORC-->>INV: price.proposed
        MGR->>INV: POST /proposals/{id}/approve
        INV-->>ORC: price.approved
        ORC->>POS: set_price
        POS->>SIM: POST /labels
    end
    INV-->>ORC: sale.completed
    WD-->>LRN: day.closed
    INV-->>LRN: outcome.recorded
    LRN->>SIM: POST /replay (one per arm)
    LRN->>MEM: POST /lessons, feedback, PUT /posteriors
    Note over ORC,MEM: next day: tasks carry the new lessons and posteriors
```
