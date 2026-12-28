# Design status – SR-2026-091

Checked against AM-SRI-06 (HLD) and AM-SRI-07 (LLD), both version 0.1, 6 December 2026, and the client brief of 5 December 2026.

"AP-01" (arithmetic in code, never the LLM) is the label used in the task. The HLD and LLD state the same rule without that label: HLD "Architecture decision"; LLD "No LLM arithmetic".

## Implemented

| Design point | Where |
|---|---|
| Deterministic stock arithmetic, projected-balance formula | `coverage.py` |
| Three tiers, 10,000 edges, 5 seconds, cycle check, `partial` | `supplier_graph.py` |
| No path means unresolved, not "no exposure"; actions blocked | `report.py`, `store.py` |
| Four calls, 24,000 input / 4,000 output tokens, 60 s, 20 s per call, one retry | `investigator.py`, `euri.py` |
| No unsupported numeric claim | `validation.py` |
| Model outage returns the calculated answer | `investigator.py` |
| Planning approval separate from execution, payload hash, version check | `store.py` |
| Reanalysis creates a new version and cancels unexecuted approvals | `store.py` |
| Prompt, model, parameters, tokens and tool versions audited | `investigator.py` |

## Deliberate differences

- **The model calls tools.** The LLD bars arbitrary tool invocation; the task asks for a tool-calling agent. The model may call only two read-only tools with checked arguments.
- **LangGraph.** The HLD makes an agent framework optional (ADR07); the task requires one.
- **SQLite and an in-memory graph**, not PostgreSQL (ADR02, ADR03). Single instance only.
- **The reviewer also runs the approved action.** The LLD wants an independent executor, which needs a third identity.
- **Stale data warns but does not block approval.** The HLD blocks it. The brief's date is already past the threshold, so blocking would stop the demo.
- **Integer units, and a ratio rounded for display.** The LLD target is decimal arithmetic.

## Not built

Source adapters, entity resolution, time-valid relationships, plant-level stock, document retrieval with access control, resumable workers and leases, idempotency keys, SSO, rate limits, external audit archive, financial exposure.

## Needed from the client

1. NanoCore site identity and the Tier-1 supplier's name and relationship.
2. Stock as-of date, plant-level stock, reservations and calendars.
3. Real product-to-plant and customer-order links.
4. Alternate supplier qualification, quantity, lead time and contract rights.
5. The freshness threshold, and who may run an approved action.
