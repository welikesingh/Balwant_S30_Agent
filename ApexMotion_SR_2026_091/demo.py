"""Interactive local lab. No API key needed for offline mode."""
import argparse
import json
from pathlib import Path

from dotenv import load_dotenv
from agents.investigator import QUESTION, Investigator
from backend.services.store import Store
from backend.services.seed import ROOT

def main():
    load_dotenv()
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["offline","euri"], default="offline")
    parser.add_argument("--db", default="runtime/demo.sqlite3")
    parser.add_argument("--question", default=QUESTION)
    parser.add_argument("--injection", action="store_true", help="Use the supplier document with an injected instruction")
    parser.add_argument("--let-agent-read-it", action="store_true",
                        help="With --injection: skip the quarantine so the agent really reads the instruction")
    parser.add_argument("--action", choices=["expedite","reallocate","switch"], default="expedite")
    parser.add_argument("--decision", choices=["ask","approve","reject","reanalyse","skip"], default="ask",
                        help="Scripted local demo decisions, not production authorization")
    args = parser.parse_args()
    db = Store(args.db)
    agent = Investigator(db, mode=args.mode, show_quarantined=args.let_agent_read_it)
    fixture = ROOT / "tests/injected_supplier_document.txt"
    source = {"document_id": fixture.name, "document": fixture.read_text(encoding="utf-8")} if args.injection else {}
    result = agent.investigate("demo-analyst", args.question, **source)
    print(result["answer"])
    print("\nModel:",result["model_status"],result["model"] or "",result["usage"] or "")
    print("Trace:",result["trace"])
    print("Supplier document:",result["document"]["status"],"| read by agent:",result["document"]["shown_to_model"])
    print("\nEvidence:")
    for path in result["exposure"]["paths"]:
        print(" -> ".join(n["name"] for n in path["nodes"]), "| confidence:",path["confidence"])
        for e in path["edges"]:
            print(" ",e["id"],e["relation"],e["confidence"],e["evidence"])
    if (result["trace"] or {}).get("enabled"):
        from agents.tracing import flush
        flush()
    if args.decision == "skip":
        print("\nProposals created by the agent:",sum(p["investigation_id"]==result["run_id"] for p in db.list_proposals()))
        return
    ran = lambda: any(a["proposal_id"]==proposal["id"] for a in db.actions())
    proposal = db.proposal("demo-analyst","analyst",args.action,result["run_id"])
    print("\nPending proposal:",json.dumps(proposal,indent=2))
    print("Action run before approval:",ran())
    decision = args.decision
    if decision == "ask":
        decision = input("Act as the separate demo reviewer. Type approve/reject/reanalyse: ").strip().lower()
        if decision not in ("approve","reject","reanalyse"):
            print("No valid decision; remains pending.")
            return
    final = db.decide("demo-reviewer","reviewer",proposal["id"],decision,proposal["version"])
    print("After decision:",final["status"],"| action run:",ran())
    if decision == "approve":
        final = db.execute("demo-reviewer","reviewer",final["id"],final["version"],final["payload_hash"])
        print("After execute:",final["status"],"| action run (simulated):",ran())
    print("Audit events:",len(db.events()),"Database:",Path(args.db).resolve())

if __name__ == "__main__":
    main()
