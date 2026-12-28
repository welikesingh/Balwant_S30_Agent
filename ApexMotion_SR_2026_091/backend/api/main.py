"""Run with uvicorn backend.api.main:app. Local POC only; do not expose publicly."""
import logging
import os
import secrets
from functools import lru_cache
from typing import Literal
from uuid import uuid4

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

from agents.investigator import QUESTION, Investigator
from backend.services.store import INCIDENT, VERSION as APPROVAL_VERSION, PolicyError, Store

load_dotenv()
app = FastAPI(title="ApexMotion Supplier Risk Intelligence", version="0.2.0-poc")
log = logging.getLogger("apexmotion")
ROOT = f"/incidents/{INCIDENT}"
STATUS = {"forbidden": 403, "not_found": 404, "conflict": 409}

@lru_cache
def store():
    return Store(os.getenv("AUDIT_DB", "runtime/apexmotion.sqlite3"))

def identity(authorization: str | None = Header(default=None)):
    analyst, reviewer = os.getenv("ANALYST_TOKEN"), os.getenv("REVIEWER_TOKEN")
    if not analyst or not reviewer or analyst == reviewer:
        raise HTTPException(503, "Configure distinct local tokens in .env")
    if authorization and authorization.startswith("Bearer "):
        token = authorization[7:].encode()  # compare_digest rejects non-ASCII str
        if secrets.compare_digest(token, analyst.encode()):
            return {"actor": "demo-analyst", "role": "analyst"}
        if secrets.compare_digest(token, reviewer.encode()):
            return {"actor": "demo-reviewer", "role": "reviewer"}
    raise HTTPException(401, "Unauthorized", headers={"WWW-Authenticate": "Bearer"})

def policy(call, *args):
    try:
        return call(*args)
    except PolicyError as exc:
        raise HTTPException(STATUS[exc.kind], str(exc))

class Ask(BaseModel):
    question: str = Field(default=QUESTION, min_length=3, max_length=500)

class Proposal(BaseModel):
    action: Literal["expedite", "reallocate", "switch"]
    investigation_id: str = Field(min_length=1, max_length=64)

class Decision(BaseModel):
    decision: Literal["approve", "reject", "reanalyse"]
    expected_version: int = Field(ge=1)

class Execution(BaseModel):
    expected_version: int = Field(ge=1)
    payload_hash: str = Field(min_length=64, max_length=64)

@app.get("/health")
def health():
    return {"status": "ok", "scope": "local POC"}

@app.get("/me")
def me(user=Depends(identity)):
    return dict(user, agent_mode=os.getenv("AGENT_MODE", "offline"))

@app.post(ROOT + "/investigate")
def investigate(body: Ask, user=Depends(identity)):
    try:
        return Investigator(store(), os.getenv("AGENT_MODE", "offline")).investigate(user["actor"], body.question)
    except Exception as exc:
        log.error("Investigation failed: %s", type(exc).__name__)
        raise HTTPException(503, "Investigation unavailable; consult local audit")

@app.get(ROOT + "/investigations/latest")
def latest(user=Depends(identity)):
    found = store().latest_investigation()
    if not found:
        raise HTTPException(404, "No investigation yet")
    return found

@app.post(ROOT + "/proposals", status_code=201)
def propose(body: Proposal, user=Depends(identity)):
    return policy(store().proposal, user["actor"], user["role"], body.action, body.investigation_id)

@app.get(ROOT + "/proposals")
def proposals(user=Depends(identity)):
    return store().list_proposals()

@app.post("/proposals/{proposal_id}/decision")
def decide(proposal_id: str, body: Decision, user=Depends(identity)):
    return policy(store().decide, user["actor"], user["role"], proposal_id, body.decision, body.expected_version)

@app.post("/proposals/{proposal_id}/execute")
def execute(proposal_id: str, body: Execution, user=Depends(identity)):
    return policy(store().execute, user["actor"], user["role"], proposal_id, body.expected_version, body.payload_hash)

@app.get(ROOT + "/audit")
def audit(user=Depends(identity)):
    if user["role"] != "reviewer":
        store().audit(user["actor"], INCIDENT, str(uuid4()), "audit.denied", {"role": user["role"]}, APPROVAL_VERSION)
        raise HTTPException(403, "Reviewer required")
    return store().events()
