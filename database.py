"""SQLite storage, account security and audit trail for SkillPulse SG 2.0."""
from __future__ import annotations
import hashlib, hmac, json, os, secrets, sqlite3, time, uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

DB_PATH = Path(os.getenv('SKILLPULSE_DB_PATH', Path(__file__).parent/'data'/'skillpulse.db'))
ROLES = ('candidate','vendor','employer','admin')
SCHEMA = '''
CREATE TABLE IF NOT EXISTS users(id TEXT PRIMARY KEY,email TEXT UNIQUE NOT NULL,password_hash TEXT NOT NULL,full_name TEXT NOT NULL,role TEXT NOT NULL CHECK(role IN ('candidate','vendor','employer','admin')),status TEXT NOT NULL CHECK(status IN ('active','pending','disabled')),org_name TEXT NOT NULL DEFAULT '',profile TEXT NOT NULL DEFAULT '{}',created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS sessions(token_hash TEXT PRIMARY KEY,user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,expires INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS jobs(id INTEGER PRIMARY KEY,owner_id TEXT NOT NULL REFERENCES users(id),data TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS courses(id INTEGER PRIMARY KEY,owner_id TEXT NOT NULL REFERENCES users(id),data TEXT NOT NULL,seats_total INTEGER NOT NULL,seats_filled INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS applications(id INTEGER PRIMARY KEY,user_id TEXT NOT NULL REFERENCES users(id),job_id INTEGER NOT NULL REFERENCES jobs(id),match_score INTEGER NOT NULL,status TEXT NOT NULL DEFAULT 'Submitted',created_at TEXT NOT NULL,UNIQUE(user_id,job_id));
CREATE TABLE IF NOT EXISTS bookings(id INTEGER PRIMARY KEY,user_id TEXT NOT NULL REFERENCES users(id),course_id INTEGER NOT NULL REFERENCES courses(id),estimated_fee REAL NOT NULL,status TEXT NOT NULL DEFAULT 'Pending',created_at TEXT NOT NULL,UNIQUE(user_id,course_id));
CREATE TABLE IF NOT EXISTS rfqs(id INTEGER PRIMARY KEY,owner_id TEXT NOT NULL REFERENCES users(id),title TEXT NOT NULL,category TEXT NOT NULL,units INTEGER NOT NULL,budget REAL NOT NULL,created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS quotes(id INTEGER PRIMARY KEY,rfq_id INTEGER NOT NULL REFERENCES rfqs(id),vendor_id TEXT NOT NULL REFERENCES users(id),amount REAL NOT NULL,notes TEXT NOT NULL,created_at TEXT NOT NULL,UNIQUE(rfq_id,vendor_id));
CREATE TABLE IF NOT EXISTS alerts(id INTEGER PRIMARY KEY,user_id TEXT NOT NULL REFERENCES users(id),keyword TEXT NOT NULL,min_score INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS notifications(id INTEGER PRIMARY KEY,user_id TEXT NOT NULL REFERENCES users(id),title TEXT NOT NULL,body TEXT NOT NULL,is_read INTEGER NOT NULL DEFAULT 0,created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS audit_logs(id INTEGER PRIMARY KEY,actor_id TEXT NOT NULL,action TEXT NOT NULL,detail TEXT NOT NULL,prev_hash TEXT NOT NULL,entry_hash TEXT NOT NULL,created_at TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS idx_notifications_user ON notifications(user_id,id);
'''

def now(): return datetime.now(timezone.utc).isoformat(timespec='seconds')
@contextmanager
def connect(path=None,write=False):
    p=Path(path or DB_PATH);p.parent.mkdir(parents=True,exist_ok=True)
    c=sqlite3.connect(p,timeout=10);c.row_factory=sqlite3.Row;c.execute('PRAGMA foreign_keys=ON')
    try:
        if write:c.execute('BEGIN IMMEDIATE')
        yield c;c.commit()
    except Exception:c.rollback();raise
    finally:c.close()

def init_db(path=None):
    with connect(path) as c:
        cols={r['name'] for r in c.execute('PRAGMA table_info(users)')}
        if cols and 'password_hash' not in cols: raise RuntimeError('Legacy database detected. Use a new database path; do not overwrite the original.')
        c.execute('PRAGMA journal_mode=WAL');c.executescript(SCHEMA)

def password_hash(password):
    salt=secrets.token_bytes(16);digest=hashlib.pbkdf2_hmac('sha256',password.encode(),salt,600_000)
    return f'{salt.hex()}:{digest.hex()}'

def verify(password,encoded):
    try:
        salt,digest=encoded.split(':');return hmac.compare_digest(hashlib.pbkdf2_hmac('sha256',password.encode(),bytes.fromhex(salt),600_000),bytes.fromhex(digest))
    except (ValueError,TypeError):return False

def audit(c,actor,action,detail):
    r=c.execute('SELECT entry_hash FROM audit_logs ORDER BY id DESC LIMIT 1').fetchone();prev=r[0] if r else '0'*64;ts=now();digest=hashlib.sha256(f'{prev}|{actor}|{action}|{detail}|{ts}'.encode()).hexdigest()
    c.execute('INSERT INTO audit_logs(actor_id,action,detail,prev_hash,entry_hash,created_at) VALUES(?,?,?,?,?,?)',(actor,action,detail,prev,digest,ts))

def audit_report(c):
    rows=[dict(r) for r in c.execute('SELECT * FROM audit_logs ORDER BY id')];prev='0'*64;valid=True
    for r in rows:
        h=hashlib.sha256(f"{prev}|{r['actor_id']}|{r['action']}|{r['detail']}|{r['created_at']}".encode()).hexdigest()
        if r['prev_hash']!=prev or h!=r['entry_hash']:valid=False
        prev=r['entry_hash']
    return {'chain_verified':valid,'total_entries':len(rows),'entries':rows[-100:][::-1]}

def user_dict(r):
    if not r:return None
    u=dict(r);u.pop('password_hash',None);u.update(json.loads(u.pop('profile')));return u

def new_user(c,email,password,name,role,org='',status=None):
    uid=uuid.uuid4().hex;status=status or ('active' if role=='candidate' else 'pending')
    profile={'skills':[],'headline':'','district':'Any','preferred_work_mode':'Hybrid','target_salary_sgd':4000,'residency':'Unknown','age':30,'skillsfuture_credit_sgd':0,'levelup_credit_sgd':0,'theme':'light','discoverable':False}
    c.execute('INSERT INTO users VALUES(?,?,?,?,?,?,?, ?,?)',(uid,email,password_hash(password),name,role,status,org,json.dumps(profile),now()));audit(c,uid,'ACCOUNT_CREATED',f'{role} account created ({status})');return uid

def token_hash(t):return hashlib.sha256(t.encode()).hexdigest()
def issue_session(c,uid):
    t=secrets.token_urlsafe(32);c.execute('DELETE FROM sessions WHERE expires<=?',(int(time.time()),));c.execute('INSERT INTO sessions VALUES(?,?,?)',(token_hash(t),uid,int(time.time())+8*3600));return t

def current_user(c,t):
    if not t:return None
    return user_dict(c.execute("SELECT u.* FROM users u JOIN sessions s ON s.user_id=u.id WHERE s.token_hash=? AND s.expires>? AND u.status='active'",(token_hash(t),int(time.time()))).fetchone())

def rows(c,sql,params=()):return [dict(r) for r in c.execute(sql,params)]
def catalog(c,table):
    assert table in ('jobs','courses')
    out=[]
    for r in c.execute(f'SELECT * FROM {table} ORDER BY id DESC'):
        d=dict(r);data=json.loads(d.pop('data'));out.append({**data,**d})
    return out

def notify(c,uid,title,body):c.execute('INSERT INTO notifications(user_id,title,body,created_at) VALUES(?,?,?,?)',(uid,title,body,now()))
