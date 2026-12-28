"""Local persistence; business changes and their audit records commit together."""
import hashlib
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

VERSION = "approval-2.0"
INCIDENT = "SR-2026-091"
TARGET = "MCU-X91"
OPTIONS = {
    "expedite": {"label": "Expedite incoming shipment",
                 "constraint": "Logistics must confirm ETA, receiving/quality release and expedite cost."},
    "reallocate": {"label": "Reallocate usable stock across plants",
                   "constraint": "Planning must validate plant stock, demand, reservations and customer priorities."},
    "switch": {"label": "Switch MCU-X91 to the alternate supplier (ALT-DEMO)",
               "constraint": "Procurement, component engineering, quality and legal must validate eligibility and contract rights."}
}
# Approval authorises planning only. Running the action is a separate, second step.
PENDING, APPROVED, EXECUTED = "PENDING_APPROVAL", "APPROVED_FOR_PLANNING", "SIMULATED_EXECUTED"
REJECTED, REANALYSIS, SUPERSEDED = "REJECTED", "REANALYSIS_REQUESTED", "SUPERSEDED"
DECISIONS = {"approve": APPROVED, "reject": REJECTED, "reanalyse": REANALYSIS}


def utc_now():
    return datetime.now(timezone.utc).isoformat()

def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))

def digest(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()


class PolicyError(Exception):
    """kind is 'forbidden', 'not_found' or 'conflict'."""
    def __init__(self, message, kind="conflict"):
        super().__init__(message)
        self.kind = kind


class Store:
    def __init__(self, path):
        self.path = str(path)
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with self.transaction() as db:
            db.executescript("""
            CREATE TABLE IF NOT EXISTS audit (
                seq INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT NOT NULL,
                actor TEXT NOT NULL, incident TEXT NOT NULL, run_id TEXT NOT NULL,
                event TEXT NOT NULL, details TEXT NOT NULL, version TEXT NOT NULL,
                payload_hash TEXT NOT NULL
            );
            CREATE TRIGGER IF NOT EXISTS audit_no_update BEFORE UPDATE ON audit
            BEGIN SELECT RAISE(ABORT, 'Audit is append only'); END;
            CREATE TRIGGER IF NOT EXISTS audit_no_delete BEFORE DELETE ON audit
            BEGIN SELECT RAISE(ABORT, 'Audit is append only'); END;
            CREATE TABLE IF NOT EXISTS investigations (
                id TEXT PRIMARY KEY, incident TEXT NOT NULL, version INTEGER NOT NULL,
                actor TEXT NOT NULL, status TEXT NOT NULL, created_at TEXT NOT NULL,
                evidence_hash TEXT NOT NULL, result TEXT NOT NULL,
                UNIQUE (incident, version)
            );
            CREATE TABLE IF NOT EXISTS proposals (
                id TEXT PRIMARY KEY, incident TEXT NOT NULL, action TEXT NOT NULL,
                requester TEXT NOT NULL, status TEXT NOT NULL, created_at TEXT NOT NULL,
                reviewer TEXT, decided_at TEXT, version INTEGER NOT NULL DEFAULT 1,
                investigation_id TEXT, investigation_version INTEGER, payload_hash TEXT
            );
            CREATE TABLE IF NOT EXISTS simulated_actions (
                proposal_id TEXT PRIMARY KEY REFERENCES proposals(id),
                action TEXT NOT NULL, actor TEXT NOT NULL, executed_at TEXT NOT NULL
            );
            """)
        with self.transaction() as db:
            # Upgrade a database created by release 1.0 in place.
            have = {r["name"] for r in db.execute("PRAGMA table_info(proposals)")}
            for name, kind in (("investigation_id", "TEXT"), ("investigation_version", "INTEGER"), ("payload_hash", "TEXT")):
                if name not in have:
                    db.execute(f"ALTER TABLE proposals ADD COLUMN {name} {kind}")

    @contextmanager
    def transaction(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        try:
            db.execute("BEGIN IMMEDIATE")
            yield db
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    def _audit(self, db, actor, incident, run_id, event, details, version):
        at = utc_now()
        payload = {"at": at, "actor": actor, "incident": incident, "run_id": run_id,
                   "event": event, "details": details, "version": version}
        db.execute("INSERT INTO audit(at,actor,incident,run_id,event,details,version,payload_hash) VALUES(?,?,?,?,?,?,?,?)",
                   (at, actor, incident, run_id, event, canonical(details), version, digest(payload)))

    def audit(self, actor, incident, run_id, event, details, version):
        with self.transaction() as db:
            self._audit(db, actor, incident, run_id, event, details, version)

    # --- investigations -------------------------------------------------------

    def save_investigation(self, actor, run_id, result, version):
        """Store the evidence a later approval will be tied to, plus its audit record."""
        status = "needs_evidence" if result["exposure"]["status"] == "unresolved" else "review_ready"
        evidence_hash = digest({"exposure": result["exposure"], "coverage": result["coverage"]})
        with self.transaction() as db:
            number = db.execute("SELECT COALESCE(MAX(version),0)+1 FROM investigations WHERE incident=?",
                                (INCIDENT,)).fetchone()[0]
            result = dict(result, investigation_version=number, status=status, evidence_hash=evidence_hash)
            db.execute("INSERT INTO investigations VALUES(?,?,?,?,?,?,?,?)",
                       (run_id, INCIDENT, number, actor, status, utc_now(), evidence_hash, canonical(result)))
            self._audit(db, actor, INCIDENT, run_id, "investigation.complete",
                        {"investigation_version": number, "status": status, "evidence_hash": evidence_hash,
                         "answer": result["answer"], "options": result["options"],
                         "model_status": result["model_status"]}, version)
        return result

    def latest_investigation(self):
        with self.transaction() as db:
            row = db.execute("SELECT * FROM investigations WHERE incident=? ORDER BY version DESC LIMIT 1",
                             (INCIDENT,)).fetchone()
        return dict(json.loads(row["result"]), status=row["status"], created_at=row["created_at"]) if row else None

    # --- proposals ------------------------------------------------------------

    def proposal(self, actor, role, action, investigation_id):
        p = str(uuid4())
        denial = kind = None
        with self.transaction() as db:
            inv = db.execute("SELECT * FROM investigations WHERE id=?", (investigation_id,)).fetchone()
            latest = db.execute("SELECT MAX(version) FROM investigations WHERE incident=?", (INCIDENT,)).fetchone()[0]
            duplicate = db.execute(
                "SELECT id FROM proposals WHERE incident=? AND action=? AND "
                "(status IN (?,?) OR (status=? AND investigation_id=?))",
                (INCIDENT, action, PENDING, APPROVED, EXECUTED, investigation_id)).fetchone()
            if role != "analyst" or action not in OPTIONS:
                denial, kind = "Only analysts may propose supported actions", "forbidden"
            elif inv is None:
                denial, kind = "Run an investigation before proposing an action", "not_found"
            elif inv["version"] != latest:
                denial, kind = "A newer investigation exists; propose from the latest one", "conflict"
            elif inv["status"] != "review_ready":
                denial, kind = f"Investigation is {inv['status']}; it cannot support an action", "conflict"
            elif duplicate:
                denial, kind = f"This action is already open or done as proposal {duplicate['id']}", "conflict"
            if denial:
                self._audit(db, actor, INCIDENT, p, "proposal.denied",
                            {"action": action, "role": role, "investigation_id": investigation_id, "reason": denial}, VERSION)
            else:
                payload = {"proposal_id": p, "action": action, "target": TARGET, "investigation_id": inv["id"],
                           "investigation_version": inv["version"], "evidence_hash": inv["evidence_hash"]}
                payload_hash = digest(payload)
                db.execute("INSERT INTO proposals(id,incident,action,requester,status,created_at,"
                           "investigation_id,investigation_version,payload_hash) VALUES(?,?,?,?,?,?,?,?,?)",
                           (p, INCIDENT, action, actor, PENDING, utc_now(), inv["id"], inv["version"], payload_hash))
                self._audit(db, actor, INCIDENT, p, "proposal.pending",
                            dict(payload, payload_hash=payload_hash, constraints=OPTIONS[action]["constraint"], version=1), VERSION)
        if denial:
            raise PolicyError(denial, kind)
        return self.get_proposal(p)

    def get_proposal(self, proposal_id):
        with self.transaction() as db:
            row = db.execute("SELECT * FROM proposals WHERE id=?", (proposal_id,)).fetchone()
        if not row:
            raise PolicyError("Unknown proposal", "not_found")
        return dict(row)

    def _guard(self, row, actor, role, expected_version, needed_status):
        if role != "reviewer":
            return "Reviewer role required", "forbidden"
        if row is None:
            return "Unknown proposal", "not_found"
        if row["requester"] == actor:
            return "The requester cannot review their own proposal", "forbidden"
        if row["status"] != needed_status or row["version"] != expected_version:
            return f"Proposal is {row['status']} at version {row['version']}", "conflict"
        return None, None

    def _evidence_changed(self, db, row):
        """LLD: newer evidence invalidates an outdated recommendation."""
        latest = db.execute("SELECT evidence_hash FROM investigations WHERE incident=? ORDER BY version DESC LIMIT 1",
                            (INCIDENT,)).fetchone()
        own = db.execute("SELECT evidence_hash FROM investigations WHERE id=?", (row["investigation_id"],)).fetchone()
        return not own or own["evidence_hash"] != latest["evidence_hash"]

    def decide(self, actor, role, proposal_id, decision, expected_version):
        # Policy check and compare-and-set occur in one transaction; denied decisions
        # are committed to audit as well. No model has a reference to this method.
        with self.transaction() as db:
            row = db.execute("SELECT * FROM proposals WHERE id=?", (proposal_id,)).fetchone()
            inputs = {"decision": decision, "expected_version": expected_version, "role": role,
                      "action": row["action"] if row else None,
                      "investigation_id": row["investigation_id"] if row else None,
                      "payload_hash": row["payload_hash"] if row else None}
            denial, kind = self._guard(row, actor, role, expected_version, PENDING)
            if not denial and decision not in DECISIONS:
                denial, kind = "Invalid decision", "conflict"
            if not denial and decision == "approve" and not row["payload_hash"]:
                denial, kind = "Proposal has no linked investigation; reject it and propose again", "conflict"
            if not denial and decision == "approve" and self._evidence_changed(db, row):
                denial, kind = "Evidence changed since this proposal; reject it and propose again", "conflict"
            if denial:
                self._audit(db, actor, INCIDENT, proposal_id, "approval.denied", dict(inputs, reason=denial), VERSION)
            else:
                db.execute("UPDATE proposals SET status=?, reviewer=?, decided_at=?, version=version+1 WHERE id=?",
                           (DECISIONS[decision], actor, utc_now(), proposal_id))
                self._audit(db, actor, INCIDENT, proposal_id, "approval." + decision, inputs, VERSION)
                if decision == "reanalyse":
                    self._invalidate(db, actor, row)
        if denial:
            raise PolicyError(denial, kind)
        return self.get_proposal(proposal_id)

    def _invalidate(self, db, actor, row):
        """LLD: a reanalysis request invalidates every unexecuted approval on that evidence."""
        db.execute("UPDATE investigations SET status='reanalysis_requested' WHERE id=?", (row["investigation_id"],))
        others = db.execute("SELECT id FROM proposals WHERE investigation_id=? AND id<>? AND status IN (?,?)",
                            (row["investigation_id"], row["id"], PENDING, APPROVED)).fetchall()
        for other in others:
            db.execute("UPDATE proposals SET status=?, version=version+1 WHERE id=?", (SUPERSEDED, other["id"]))
            self._audit(db, actor, INCIDENT, other["id"], "proposal.superseded",
                        {"reason": "reanalysis requested", "by_proposal": row["id"]}, VERSION)

    def execute(self, actor, role, proposal_id, expected_version, payload_hash):
        """Second gate: runs only an approved proposal whose payload is exactly the approved one."""
        with self.transaction() as db:
            row = db.execute("SELECT * FROM proposals WHERE id=?", (proposal_id,)).fetchone()
            inputs = {"expected_version": expected_version, "role": role, "payload_hash": payload_hash,
                      "action": row["action"] if row else None}
            denial, kind = self._guard(row, actor, role, expected_version, APPROVED)
            if not denial and row["payload_hash"] != payload_hash:
                denial, kind = "Payload differs from the approved one", "conflict"
            if not denial and self._evidence_changed(db, row):
                denial, kind = "Evidence changed since approval; it can no longer be run", "conflict"
            if denial:
                self._audit(db, actor, INCIDENT, proposal_id, "execution.denied", dict(inputs, reason=denial), VERSION)
            else:
                db.execute("INSERT INTO simulated_actions VALUES(?,?,?,?)", (proposal_id, row["action"], actor, utc_now()))
                db.execute("UPDATE proposals SET status=?, version=version+1 WHERE id=?", (EXECUTED, proposal_id))
                self._audit(db, actor, INCIDENT, proposal_id, "action.simulated",
                            dict(inputs, part=TARGET, external_write=False), VERSION)
        if denial:
            raise PolicyError(denial, kind)
        return self.get_proposal(proposal_id)

    def list_proposals(self):
        with self.transaction() as db:
            return [dict(r) for r in db.execute("SELECT * FROM proposals ORDER BY created_at")]

    def events(self):
        with self.transaction() as db:
            return [dict(r, details=json.loads(r["details"])) for r in db.execute("SELECT * FROM audit ORDER BY seq")]

    def actions(self):
        with self.transaction() as db:
            return [dict(r) for r in db.execute("SELECT * FROM simulated_actions")]
