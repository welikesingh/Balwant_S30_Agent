import os
import secrets
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from backend.api.main import app, store

class ApiTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        analyst, reviewer = secrets.token_urlsafe(24), secrets.token_urlsafe(24)
        env = patch.dict(os.environ, {"ANALYST_TOKEN":analyst,"REVIEWER_TOKEN":reviewer,
             "AUDIT_DB":str(Path(directory.name)/"api.sqlite3"),"AGENT_MODE":"offline"})
        env.start()
        self.addCleanup(env.stop)
        store.cache_clear()
        self.addCleanup(store.cache_clear)
        self.a = {"Authorization":"Bearer "+analyst}
        self.r = {"Authorization":"Bearer "+reviewer}
        self.client = TestClient(app)
    def test_flow(self):
        root = "/incidents/SR-2026-091"
        self.assertEqual(self.client.post(root+"/investigate",json={}).status_code,401)
        result = self.client.post(root+"/investigate",json={},headers=self.a)
        self.assertEqual(result.status_code,200,result.text)
        self.assertEqual(result.json()["coverage"]["pre_receipt_shortage"],24500)
        run_id = result.json()["run_id"]
        self.assertEqual(self.client.get(root+"/investigations/latest",headers=self.r).json()["run_id"],run_id)
        self.assertEqual(self.client.post(root+"/proposals",json={"action":"expedite"},headers=self.a).status_code,422)
        body = {"action":"expedite","investigation_id":run_id}
        self.assertEqual(self.client.post(root+"/proposals",json=body,headers=self.r).status_code,403)
        p = self.client.post(root+"/proposals",json=body,headers=self.a).json()
        self.assertEqual(p["status"],"PENDING_APPROVAL")
        self.assertEqual(self.client.post(root+"/proposals",json=body,headers=self.a).status_code,409)
        decision, execute = f"/proposals/{p['id']}/decision", f"/proposals/{p['id']}/execute"
        body = {"decision":"approve","expected_version":1}
        self.assertEqual(self.client.post(decision,json=body,headers=self.a).status_code,403)
        self.assertEqual(self.client.post(decision,json=body,headers=self.r).json()["status"],"APPROVED_FOR_PLANNING")
        self.assertEqual(self.client.post(decision,json=body,headers=self.r).status_code,409)
        self.assertEqual(store().actions(),[])
        run = {"expected_version":2,"payload_hash":p["payload_hash"]}
        self.assertEqual(self.client.post(execute,json=run,headers=self.a).status_code,403)
        self.assertEqual(self.client.post(execute,json=run,headers=self.r).json()["status"],"SIMULATED_EXECUTED")
        self.assertEqual(self.client.get(root+"/audit",headers=self.a).status_code,403)
        self.assertEqual(self.client.get(root+"/audit",headers=self.r).status_code,200)
        self.assertEqual(len(store().actions()),1)

    def test_identity_and_errors(self):
        self.assertEqual(self.client.get("/me",headers=self.a).json()["role"],"analyst")
        self.assertEqual(self.client.get("/me",headers={"Authorization":"Bearer \u00e9".encode("latin-1")}).status_code,401)
        missing = self.client.post("/proposals/nope/decision",json={"decision":"reanalyse","expected_version":1},headers=self.r)
        self.assertEqual(missing.status_code,404)
        self.assertEqual(self.client.get("/incidents/SR-2026-091/investigations/latest",headers=self.a).status_code,404)
