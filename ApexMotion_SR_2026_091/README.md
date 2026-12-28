# ApexMotion Supplier Risk Intelligence – SR-2026-091

A local vertical slice of the NanoCore fire case: trace the exposure, calculate the shortage, let an agent explain it, and approve a mitigation. It uses seed data only. It does not connect to the eight enterprise systems, and running an action is always simulated.

## To run it

You need Docker Desktop running and Python 3.12. Run these from the project folder.

1. Create `.env` if you don't have one. This adds two random sign-in tokens and never overwrites an existing file.

   ```powershell
   py -3.12 setup_env.py
   ```

2. In `.env`, set `EURI_API_KEY` to your key and `AGENT_MODE=euri`. With `AGENT_MODE=offline` you get the calculations only, and no key is needed.
3. Optional: turn on [LangSmith traces](#langsmith-traces).
4. Start the API and the screen:

   ```powershell
   docker compose up --build
   ```

5. Open http://127.0.0.1:8080 and sign in with the `ANALYST_TOKEN` value from `.env`. Select **Investigate**, then **Propose for approval** on an option.
6. Open a second browser window and sign in with `REVIEWER_TOKEN`. Select **Approve**, then **Run (simulated)**. The audit log is at the bottom of the page.
7. Press Ctrl+C to stop, then run `docker compose down`. Your cases and audit log are kept; `docker compose down -v` deletes them.

After changing `.env`, run `docker compose up` again so the API picks it up.

## Run without Docker (Windows PowerShell)

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python setup_env.py                      # creates .env with two random tokens; never overwrites
python -m unittest discover
python demo.py                           # offline: calculations only, no key needed
```

`requirements-offline.txt` is enough for offline mode without the agent.

### Agent on EURI

Put `EURI_API_KEY` in `.env`, then:

```powershell
python demo.py --mode euri
python demo.py --mode euri --question "Which plants are exposed?" --decision skip
```

For the API and screen, also set `AGENT_MODE=euri` in `.env`.

### API and React screen

```powershell
uvicorn backend.api.main:app --port 8000     # terminal 1; API docs at http://127.0.0.1:8000/docs
cd frontend; npm install; npm run dev        # terminal 2; http://127.0.0.1:5173
```

Sign in with `ANALYST_TOKEN` to investigate and propose. Sign in with `REVIEWER_TOKEN` (a second browser window) to approve, run and read the audit log.

### LangSmith traces

Add to `.env`:

```text
LANGSMITH_TRACING=true
LANGSMITH_API_KEY=<your key>
LANGSMITH_PROJECT=apexmotion-sr-2026-091
```

Each agent run is one trace, whose ID equals the `run_id` in the audit log. Offline runs are not traced. **Tracing uploads prompts, tool results and supplier text to LangSmith**, so it is off by default.

## How it works

[![The agent's 16 calls between people, the agent, the EURI model, the tools and the database](docs/Calls_for_Agent.png)](docs/agent_explainer.html)

This is a preview of the interactive walkthrough. To step through each call, open [docs/agent_explainer.html](docs/agent_explainer.html) in a browser.

```text
question ─> screen supplier document ─> EURI model <─> trace_supplier_exposure   (read only)
                                            │      <─> calculate_stock_coverage  (read only)
                                            v
                              deterministic answer check ─ fail twice ─> calculated answer only
                                            v
                               saved investigation + evidence hash
analyst proposes ─> PENDING_APPROVAL ─ reviewer ─> APPROVED_FOR_PLANNING ─ reviewer runs ─> SIMULATED_EXECUTED
                                            └─> REJECTED or REANALYSIS_REQUESTED
```

| Path | Role |
|---|---|
| `data/incident.json` | Brief facts, plus demo records marked `synthetic` or `ASSUMPTION` |
| `backend/services/coverage.py` | All stock arithmetic (AP-01) and the freshness check |
| `backend/services/supplier_graph.py` | Typed graph and bounded walk |
| `backend/services/store.py` | Investigations, approvals, audit log (SQLite) |
| `backend/services/safety.py` | Screening and wrapping of supplier documents |
| `agents/investigator.py` | LangGraph agent; `validation.py` checks it, `report.py` writes the calculated text |
| `agents/euri.py`, `agents/tracing.py` | EURI transport and LangSmith settings |
| `frontend/` | React case screen |
| `infra/`, `compose.yaml` | Docker files for the API and the screen |

## The numbers

- 142,000 / 18,500 = **7.68 days** of cover. Seven full days are covered.
- Day 8 is short 6,000 and day 9 is short 18,500: **24,500 units** before the shipment is usable on day 10.
- The 80,000 units also run out. Stock is short again on **day 14** (12,500 that day), or **day 13** if the first shortage is carried as backlog. This assumes no further orders.
- If the shipment were usable on day 9 the first shortage would be 6,000; on day 8 it would be 0.

Assumptions: constant daily use, pooled stock, and day 10 usability (from the task). The brief gives no stock date, so its own date (2026-12-05) is used. Day numbers count from then, and data older than 7 days is flagged as stale but not blocked.

## Graph

`Supplier OPERATES Site`, `Supplier SOURCES_FROM Supplier`, `Supplier SUPPLIES Component`, `Component USED_IN Product`, `Product PRODUCED_AT Plant`, `Plant FULFILLS CustomerOrder`, `Supplier ALTERNATE_FOR Component`. `OPERATES` and `FULFILLS` are added to connect the required node types.

The walk covers up to three supplier tiers, 10,000 edges and 5 seconds. If it hits a limit it returns `partial=true`. A path's confidence is its weakest edge: Confirmed > Declared > Inferred > Unverified. "Confirmed" means stated in the brief, not independently verified.

## What the agent can and cannot do

- It has two read-only tools. It has no tool or code path to propose, approve or run anything.
- Limits: four model calls, 24,000 input tokens, 60 seconds, one corrected attempt.
- An answer is rejected if it has a number no tool returned, a percentage or money, an unknown evidence ID, a missing option, or a claim that something was approved. The main question must also quote the key figures and the confidence tier.
- **Limit of the check:** it proves a number came from a tool, not that the sentence around it is right. The calculated figures are always shown beside the agent's text; trust those if they differ.

## Injection safety

A supplier document that matches known instruction patterns is withheld from the agent. Rewording can evade that, so the real controls are the read-only tools, the answer check and human approval. Tests cover three cases:

1. The injected document is quarantined.
2. The agent reads it and a scripted model obeys it. The answer is rejected and nothing is proposed.
3. The live EURI model reads it. This is opt-in: `$env:RUN_LIVE_EURI=1; python -m unittest tests.test_agent`.

See it yourself: `python demo.py --mode euri --injection --let-agent-read-it --decision skip`. These tests do not prove immunity to every injection.

## Approval and audit

- A proposal needs the latest completed investigation, and the same action cannot be open twice. The requester cannot review it.
- Approving runs nothing. Running is a second step that must present the approved payload hash.
- New evidence blocks older proposals. A reanalysis request cancels unexecuted approvals on the same investigation.
- Every step records who, what, when, inputs and tool version. Decisions and their audit record commit together, and audit rows cannot be updated or deleted through SQL. A database administrator could still replace the file.

## API

| Method | Route | Who |
|---|---|---|
| GET | `/health` | Public |
| GET | `/me` | Any token |
| POST | `/incidents/SR-2026-091/investigate` `{"question": "..."}` (optional) | Any token |
| GET | `/incidents/SR-2026-091/investigations/latest` | Any token |
| POST | `/incidents/SR-2026-091/proposals` `{"action", "investigation_id"}` | Analyst |
| GET | `/incidents/SR-2026-091/proposals` | Any token |
| POST | `/proposals/{id}/decision` `{"decision": "approve\|reject\|reanalyse", "expected_version"}` | Reviewer |
| POST | `/proposals/{id}/execute` `{"expected_version", "payload_hash"}` | Reviewer |
| GET | `/incidents/SR-2026-091/audit` | Reviewer |

Two fixed local tokens stand in for SSO. Do not expose this to the internet. Design status against the HLD and LLD is in [docs/BUILD_PLAN.md](docs/BUILD_PLAN.md).


Preview[./]