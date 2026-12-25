import concurrent.futures
import json
import os
import sqlite3
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError
from meta import Store, Conflict, Denied, handler
from worker import call

class BrokerTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.path=Path(self.tmp.name)/"state.sqlite"
        self.s=Store(self.path)
        self.a=self.s.enroll("builder-a","builder")["token"]
        self.b=self.s.enroll("builder-b","builder")["token"]
        self.qa=self.s.enroll("qa-a","qa")["token"]
        self.s.goal("g","Demo only")
        self.s.add("t","g","builder","Draft a test","Evidence of tests")
    def tearDown(self): self.tmp.cleanup()
    def claim(self): return self.s.claim(self.a)
    def expire(self, ident="t"):
        with self.s.tx() as db: db.execute("UPDATE tasks SET expires=0 WHERE id=?",(ident,))
    def submit(self, t, token=None):
        return self.s.worker_update(token or self.a,t["id"],t["lease"],"submit","draft","test-report.md")
    def test_claim_is_atomic(self):
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            a,b=list(pool.map(self.s.claim,[self.a,self.b]))
        self.assertEqual(sum(x is not None for x in (a,b)),1)
    def test_role_scope(self):
        self.assertIsNone(self.s.claim(self.qa))
        self.assertRaises(Denied,self.s.claim,"invalid")
    def test_one_active_lease(self):
        self.claim()
        self.s.add("t2","g","builder","second","evidence")
        self.assertRaises(Conflict,self.s.claim,self.a)
    def test_other_agent_cannot_submit(self):
        t=self.claim()
        self.assertRaises(Denied,self.submit,t,self.b)
    def test_restart_and_review(self):
        t=self.claim()
        self.s=Store(self.path)
        self.assertRaises(Conflict,self.s.review,"t",True,"premature")
        self.assertEqual(self.submit(t)["state"],"review")
        self.assertTrue(self.submit(t)["idempotent"])
        self.assertRaises(Conflict,self.s.worker_update,self.a,"t",t["lease"],"submit","different","evidence")
        self.s.review("t",True,"independent check passed")
        self.assertEqual(self.s.snapshot()["tasks"][0]["state"],"done")
    def test_dependency_waits_for_review(self):
        self.s.add("check","g","qa","QA","test report","t")
        self.assertIsNone(self.s.claim(self.qa))
        self.submit(self.claim())
        self.assertIsNone(self.s.claim(self.qa))
        self.s.review("t",True,"reviewed")
        self.assertEqual(self.s.claim(self.qa)["id"],"check")
    def test_recovery_and_stale_lease(self):
        old=self.claim()
        self.expire()
        self.assertRaises(Conflict,self.submit,old)
        new=self.s.claim(self.b)
        self.assertEqual(new["attempts"],2)
        self.assertNotEqual(new["lease"],old["lease"])
        self.assertRaises(Denied,self.submit,old)
        self.submit(new,self.b)
    def test_three_expiries_block_until_retry(self):
        for _ in range(3):
            self.claim()
            self.expire()
        self.assertIsNone(self.s.claim(self.a))
        self.assertEqual(self.s.snapshot()["tasks"][0]["state"],"blocked")
        self.s.retry("t","investigated")
        self.assertEqual(self.claim()["attempts"],1)
    def test_revoke(self):
        t=self.claim()
        self.s.revoke("builder-a")
        self.assertRaises(Denied,self.submit,t)
        self.assertEqual(self.s.claim(self.b)["id"],"t")
    def test_renew(self):
        t=self.claim()
        updated=self.s.worker_update(self.a,"t",t["lease"],"renew",seconds=600)
        self.assertGreater(updated["expires"],t["expires"])
    def test_evidence_and_redaction(self):
        t=self.claim()
        self.assertRaises(ValueError,self.s.worker_update,self.a,"t",t["lease"],"submit","result","")
        serial=json.dumps(self.s.snapshot())
        self.assertNotIn(t["lease"],serial)
        self.assertNotIn(self.a,serial)
        self.assertNotIn("token_hash",serial)
    def test_cross_goal_dependency_rejected(self):
        self.s.goal("g2","Other")
        self.assertRaises(ValueError,self.s.add,"t2","g2","qa","check","test","t")
    def test_fail_and_retry(self):
        t=self.claim()
        self.s.worker_update(self.a,"t",t["lease"],"fail","test failed","log")
        self.assertIsNone(self.s.claim(self.b))
        self.s.retry("t","reviewed failure")
        self.assertEqual(self.s.claim(self.b)["id"],"t")
    def test_http_roundtrip(self):
        server=ThreadingHTTPServer(("127.0.0.1",0),handler(self.s))
        thread=threading.Thread(target=server.serve_forever,daemon=True)
        thread.start()
        try:
            base=f"http://127.0.0.1:{server.server_address[1]}"
            with self.assertRaises(HTTPError) as cm: call(base,"wrong","/v1/claim",{})
            self.assertEqual(cm.exception.code,403)
            t=call(base,self.a,"/v1/claim",{})["task"]
            r=call(base,self.a,"/v1/task",{"id":t["id"],"lease":t["lease"],"action":"submit","result":"draft","evidence":"test-report.md"})
            self.assertEqual(r["state"],"review")
        finally:
            server.shutdown(); server.server_close(); thread.join()
    def test_no_cleartext_remote_worker(self):
        self.assertRaises(ValueError,call,"http://example.invalid",self.a,"/v1/claim",{})
    @unittest.skipUnless(os.name=="posix","POSIX permissions")
    def test_db_private(self):
        self.assertEqual(self.path.stat().st_mode & 0o777,0o600)
        self.path.chmod(0o644)
        self.assertRaises(PermissionError,Store,self.path)

if __name__=="__main__": unittest.main()
