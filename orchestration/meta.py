"""Meta-Bot: a small durable execution broker. Python 3.11+, standard library."""
import argparse
import hashlib
import hmac
import json
import os
import secrets
import sqlite3
import sys
import time
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

ROLES = ("lead", "advisor", "builder", "qa", "designer", "reviewer")
MAX_BODY = 65536
SCHEMA = """
CREATE TABLE IF NOT EXISTS agents(id TEXT PRIMARY KEY, role TEXT NOT NULL, token_hash TEXT NOT NULL UNIQUE, enabled INTEGER NOT NULL DEFAULT 1, last_seen REAL);
CREATE TABLE IF NOT EXISTS goals(id TEXT PRIMARY KEY, title TEXT NOT NULL, created REAL NOT NULL);
CREATE TABLE IF NOT EXISTS tasks(id TEXT PRIMARY KEY, goal TEXT NOT NULL REFERENCES goals(id), role TEXT NOT NULL, brief TEXT NOT NULL, acceptance TEXT NOT NULL, dependency TEXT REFERENCES tasks(id), state TEXT NOT NULL DEFAULT 'ready', agent TEXT REFERENCES agents(id), lease TEXT, expires REAL, attempts INTEGER NOT NULL DEFAULT 0, evidence TEXT, result TEXT, created REAL NOT NULL);
CREATE TABLE IF NOT EXISTS events(seq INTEGER PRIMARY KEY AUTOINCREMENT, at REAL NOT NULL, actor TEXT NOT NULL, task TEXT, kind TEXT NOT NULL, detail TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS claim_idx ON tasks(state,role,created);
"""
class Conflict(Exception): pass
class Denied(Exception): pass

def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()

def valid(s, name, limit=4096):
    if not isinstance(s, str) or not s.strip() or len(s) > limit:
        raise ValueError(f"invalid {name}")
    return s.strip()

class Store:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        # Never create a world-readable database, including on first launch.
        fd = os.open(self.path, os.O_CREAT | os.O_RDWR, 0o600)
        os.close(fd)
        if os.name == "posix" and self.path.stat().st_mode & 0o077:
            raise PermissionError("database must be private (chmod 600)")
        with self.tx() as db:
            db.executescript(SCHEMA)

    @contextmanager
    def tx(self):
        db = sqlite3.connect(self.path, timeout=10, isolation_level=None)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        try:
            db.execute("BEGIN IMMEDIATE")
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    @staticmethod
    def event(db, actor, task, kind, detail=""):
        db.execute("INSERT INTO events(at,actor,task,kind,detail) VALUES(?,?,?,?,?)",
                   (time.time(),actor,task,kind,detail))

    def enroll(self, agent, role):
        agent = valid(agent,"agent",100)
        if role not in ROLES: raise ValueError("unknown role")
        token = secrets.token_urlsafe(32)
        with self.tx() as db:
            db.execute("INSERT INTO agents(id,role,token_hash) VALUES(?,?,?)",(agent,role,digest(token)))
            self.event(db,"operator",None,"enrolled",agent)
        return {"agent":agent,"token":token}

    def revoke(self, agent):
        with self.tx() as db:
            if not db.execute("UPDATE agents SET enabled=0 WHERE id=? AND enabled=1",(agent,)).rowcount:
                raise Conflict("agent unknown or already revoked")
            db.execute("UPDATE tasks SET expires=0 WHERE state='leased' AND agent=?",(agent,))
            self.recover(db,time.time())
            self.event(db,"operator",None,"revoked",agent)

    def goal(self, ident, title):
        with self.tx() as db:
            db.execute("INSERT INTO goals VALUES(?,?,?)",(valid(ident,"goal",100),valid(title,"title"),time.time()))
            self.event(db,"operator",None,"goal_created",ident)

    def add(self, ident, goal, role, brief, acceptance, dependency=None):
        if role not in ROLES: raise ValueError("unknown role")
        with self.tx() as db:
            if dependency:
                parent=db.execute("SELECT goal FROM tasks WHERE id=?",(dependency,)).fetchone()
                if not parent or parent["goal"]!=goal: raise ValueError("dependency must be an existing task in the same goal")
            db.execute("INSERT INTO tasks(id,goal,role,brief,acceptance,dependency,created) VALUES(?,?,?,?,?,?,?)",
                       (valid(ident,"task",100),goal,role,valid(brief,"brief",16000),valid(acceptance,"acceptance",16000),dependency,time.time()))
            self.event(db,"operator",ident,"created")

    @staticmethod
    def recover(db, now):
        for row in db.execute("SELECT id,attempts FROM tasks WHERE state='leased' AND expires<=?",(now,)).fetchall():
            state="blocked" if row["attempts"]>=3 else "ready"
            db.execute("UPDATE tasks SET state=?,agent=NULL,lease=NULL,expires=NULL WHERE id=?",(state,row["id"]))
            Store.event(db,"system",row["id"],"lease_expired",state)

    @staticmethod
    def auth(db, token):
        if not token or len(token)>256: raise Denied("unauthorized")
        row=db.execute("SELECT id,role,token_hash FROM agents WHERE token_hash=? AND enabled=1",(digest(token),)).fetchone()
        if not row or not hmac.compare_digest(row["token_hash"],digest(token)): raise Denied("unauthorized")
        db.execute("UPDATE agents SET last_seen=? WHERE id=?",(time.time(),row["id"]))
        return row

    def claim(self, token, seconds=300):
        if type(seconds) is not int or not 5<=seconds<=3600: raise ValueError("lease_seconds must be 5..3600")
        with self.tx() as db:
            agent=self.auth(db,token)
            now=time.time()
            self.recover(db,now)
            if db.execute("SELECT 1 FROM tasks WHERE state='leased' AND agent=?",(agent["id"],)).fetchone():
                raise Conflict("agent already has an active lease")
            row=db.execute("""SELECT t.id FROM tasks t LEFT JOIN tasks p ON p.id=t.dependency
                WHERE t.state='ready' AND t.role=? AND (t.dependency IS NULL OR p.state='done')
                ORDER BY t.created,t.id LIMIT 1""",(agent["role"],)).fetchone()
            if not row: return None
            lease=secrets.token_urlsafe(24)
            db.execute("UPDATE tasks SET state='leased',agent=?,lease=?,expires=?,attempts=attempts+1 WHERE id=?",
                       (agent["id"],lease,now+seconds,row["id"]))
            self.event(db,agent["id"],row["id"],"claimed")
            return dict(db.execute("SELECT * FROM tasks WHERE id=?",(row["id"],)).fetchone())

    def worker_update(self, token, ident, lease, action, result="", evidence="", seconds=300):
        if action not in ("renew","submit","fail"): raise ValueError("unknown action")
        if action=="renew" and (type(seconds) is not int or not 5<=seconds<=3600): raise ValueError("invalid lease_seconds")
        if action!="renew":
            result=valid(result,"result",16000)
            evidence=valid(evidence,"evidence",16000)
        with self.tx() as db:
            agent=self.auth(db,token)
            now=time.time()
            row=db.execute("SELECT * FROM tasks WHERE id=?",(ident,)).fetchone()
            if not row or row["agent"]!=agent["id"] or not isinstance(lease,str) or not hmac.compare_digest(row["lease"] or "",lease):
                raise Denied("not lease owner")
            # An identical retry is safe even if the first response was lost.
            target="review" if action=="submit" else "blocked"
            if action!="renew" and row["state"]==target and row["result"]==result and row["evidence"]==evidence:
                return {"state":target,"idempotent":True}
            if row["state"]!="leased" or row["expires"]<=now: raise Conflict("lease expired or inactive")
            if action=="renew":
                db.execute("UPDATE tasks SET expires=? WHERE id=?",(now+seconds,ident))
                self.event(db,agent["id"],ident,"renewed")
                return {"state":"leased","expires":now+seconds}
            db.execute("UPDATE tasks SET state=?,result=?,evidence=?,expires=NULL WHERE id=?",(target,result,evidence,ident))
            self.event(db,agent["id"],ident,action,evidence)
            return {"state":target}

    def review(self, ident, accept, note):
        note=valid(note,"review note",16000)
        with self.tx() as db:
            state="done" if accept else "blocked"
            if not db.execute("UPDATE tasks SET state=?,lease=NULL WHERE id=? AND state='review'",(state,ident)).rowcount:
                raise Conflict("task is not awaiting review")
            self.event(db,"operator",ident,"approved" if accept else "rejected",note)

    def retry(self, ident, note):
        note=valid(note,"retry note")
        with self.tx() as db:
            if not db.execute("UPDATE tasks SET state='ready',agent=NULL,lease=NULL,expires=NULL,attempts=0,result=NULL,evidence=NULL WHERE id=? AND state='blocked'",(ident,)).rowcount:
                raise Conflict("task is not blocked")
            self.event(db,"operator",ident,"retry",note)

    def snapshot(self):
        with self.tx() as db:
            self.recover(db,time.time())
            return {
                "goals":[dict(r) for r in db.execute("SELECT * FROM goals ORDER BY created")],
                "agents":[dict(r) for r in db.execute("SELECT id,role,enabled,last_seen FROM agents ORDER BY id")],
                "tasks":[dict(r) for r in db.execute("SELECT id,goal,role,brief,acceptance,dependency,state,agent,attempts,expires,result,evidence FROM tasks ORDER BY created")],
                "events":[dict(r) for r in db.execute("SELECT * FROM events ORDER BY seq DESC LIMIT 100")]
            }

def handler(store):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_): pass  # never log bearer tokens or request bodies
        def reply(self, status, value):
            data=json.dumps(value).encode()
            self.send_response(status)
            self.send_header("Content-Type","application/json")
            self.send_header("Cache-Control","no-store")
            self.send_header("Content-Length",str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if self.path=="/health": self.reply(200,{"service":"meta-bot","status":"ok"})
            else: self.reply(404,{"error":"not found"})

        def do_POST(self):
            try:
                if self.headers.get("Transfer-Encoding"): raise ValueError("unsupported transfer encoding")
                length=int(self.headers.get("Content-Length","0"))
                if not 0<length<=MAX_BODY: raise ValueError("invalid body length")
                body=json.loads(self.rfile.read(length))
                if not isinstance(body,dict): raise ValueError("expected JSON object")
                auth=self.headers.get("Authorization","")
                if not auth.startswith("Bearer "): raise Denied("unauthorized")
                token=auth[7:]
                path=urlsplit(self.path).path
                if path=="/v1/claim":
                    value={"task":store.claim(token,body.get("lease_seconds",300))}
                elif path=="/v1/task":
                    value=store.worker_update(token,body.get("id"),body.get("lease"),body.get("action"),body.get("result",""),body.get("evidence",""),body.get("lease_seconds",300))
                else: return self.reply(404,{"error":"not found"})
                self.reply(200,value)
            except Denied: self.reply(403,{"error":"unauthorized"})
            except Conflict as e: self.reply(409,{"error":str(e)})
            except (ValueError,TypeError,UnicodeError): self.reply(400,{"error":"invalid request"})
            except sqlite3.Error: self.reply(503,{"error":"database unavailable"})
    return Handler

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db",default=os.environ.get("METABOT_DB",str(Path.home()/".meta-bot"/"state.sqlite")))
    sub=p.add_subparsers(dest="cmd",required=True)
    sub.add_parser("init")
    en=sub.add_parser("enroll"); en.add_argument("agent"); en.add_argument("role",choices=ROLES)
    re=sub.add_parser("revoke"); re.add_argument("agent")
    go=sub.add_parser("goal"); go.add_argument("id"); go.add_argument("title")
    ta=sub.add_parser("task")
    for field in ("id","goal"): ta.add_argument(field)
    ta.add_argument("role",choices=ROLES); ta.add_argument("brief"); ta.add_argument("--acceptance",required=True); ta.add_argument("--after")
    for name in ("approve","reject","retry"):
        pr=sub.add_parser(name); pr.add_argument("id"); pr.add_argument("--note",required=True)
    sub.add_parser("status")
    sv=sub.add_parser("serve"); sv.add_argument("--port",type=int,default=7720)
    args=p.parse_args()
    try:
        s=Store(args.db)
        cmd=args.cmd
        if cmd=="serve":
            with ThreadingHTTPServer(("127.0.0.1",args.port),handler(s)) as server:
                print(f"Meta-Bot listening on 127.0.0.1:{args.port}",flush=True)
                server.serve_forever()
            return
        if cmd=="enroll": value=s.enroll(args.agent,args.role)
        elif cmd=="status": value=s.snapshot()
        else:
            if cmd=="goal": s.goal(args.id,args.title)
            elif cmd=="task": s.add(args.id,args.goal,args.role,args.brief,args.acceptance,args.after)
            elif cmd=="revoke": s.revoke(args.agent)
            elif cmd=="retry": s.retry(args.id,args.note)
            elif cmd in ("approve","reject"): s.review(args.id,cmd=="approve",args.note)
            value={"ok":True}
        print(json.dumps(value,indent=2))
    except (ValueError,Conflict,sqlite3.IntegrityError,PermissionError) as e:
        print(f"error: {e}",file=sys.stderr); sys.exit(1)
    except KeyboardInterrupt: pass
if __name__=="__main__": main()
