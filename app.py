"""SkillPulse SG 3.2: dependency-light HTTP API and role-specific web interface."""
from __future__ import annotations
import hashlib, ipaddress
import argparse, base64, getpass, json, logging, math, os, re, secrets, sqlite3, time, threading
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from http.cookies import SimpleCookie
from pathlib import Path
from urllib.parse import urlparse, parse_qs
import database as db
import secrets_manager as sm
import matcher, resume_parser, qr_generator
from event_bus import EventBus
BASE=Path(__file__).resolve().parent
BUS=EventBus()
RATE_LOCK=threading.Lock(); RATE={}
ACCOUNT_RATE={}
class APIError(Exception):
    def __init__(self,status,message):self.status=status;super().__init__(message)
def require(ok,msg='Forbidden',status=403):
    if not ok:raise APIError(status,msg)
def textval(v,maxlen=200):return str(v or '').strip()[:maxlen]
def number(v,lo,hi):
    n=float(v);require(math.isfinite(n) and lo<=n<=hi,f'Enter a number between {lo} and {hi}',400);return n
def skills(v):
    require(isinstance(v,str),'Skills must be comma-separated text',400)
    return list(dict.fromkeys(x.strip()[:80] for x in v.split(',') if x.strip()))[:60]
def role(u,*roles):require(u and u['role'] in roles)
def valid_email(e):return bool(re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',e)) and len(e)<=254
def check_password(p):require(isinstance(p,str) and 12<=len(p)<=128,'Password must contain 12–128 characters',400)
def get_one(c,table,i):
    assert table in ('jobs','courses','applications','bookings','rfqs','users')
    r=c.execute(f'SELECT * FROM {table} WHERE id=?',(i,)).fetchone();require(r,'Record not found',404);return r

def job_fields(b,u,previous=None):
    previous=previous or {}
    title=textval(b.get('title'));req=skills(b.get('skills',''))
    require(title and req,'Job title and skills required',400)
    low=number(b.get('salary_min_sgd'),0,100000);high=number(b.get('salary_max_sgd'),low,100000)
    mode=b.get('work_mode');require(mode in ('Hybrid','Remote','On-site'),'Invalid work mode',400)
    old={x['name'].casefold():x for x in previous.get('required_skills',[])}
    return {**previous,'title':title,'company':u['org_name'],'sector':textval(b.get('sector')),
            'district':textval(b.get('district')),'work_mode':mode,'salary_min_sgd':low,'salary_max_sgd':high,
            'summary':textval(b.get('summary'),3000),'required_skills':[
                {**old.get(x.casefold(),{'weight':1.6,'category':'core'}),'name':x} for x in req]}

def valid_intake_date(value):
    if not isinstance(value,str) or not re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}',value):return False
    try:date.fromisoformat(value);return True
    except ValueError:return False

def course_intake(b,previous):
    value=b.get('next_intake','')
    old=previous.get('next_intake','')
    # Preserve legacy free-text schedules during unrelated edits. Never guess a year.
    if value=='' and old and not valid_intake_date(old):return old
    require(valid_intake_date(value),'Select a valid next intake date (YYYY-MM-DD)',400)
    return value

def course_fields(b,u,previous=None):
    previous=previous or {}
    title=textval(b.get('title'));sk=skills(b.get('skills',''))
    require(title and sk,'Course title and skills required',400)
    seats=number(b.get('seats_total'),1,1000)
    require(seats.is_integer(),'Seats must be a whole number',400)
    description=b.get('description',previous.get('description',''))
    require(isinstance(description,str) and len(description)<=3000,'Course description must be text up to 3,000 characters',400)
    co={**previous,'title':title,'provider':u['org_name'],
        'duration':textval(b.get('duration')),'full_fee_sgd':number(b.get('full_fee_sgd'),0,100000),
        'next_intake':course_intake(b,previous),'skills_covered':sk,
        'levelup_eligible':b.get('levelup_eligible') is True,'wsg_ccp':b.get('wsg_ccp') is True,
        'description':description.strip()}
    return co,int(seats)

def account_fields(b,target):
    name=b.get('full_name',target['full_name']);email=b.get('email',target['email'])
    require(isinstance(name,str) and 0<len(name.strip())<=100,'Enter a valid full name',400)
    require(isinstance(email,str) and valid_email(email.strip().lower()),'Enter a valid email',400)
    org=target['org_name']
    if target['role'] in ('employer','vendor'):
        org=b.get('org_name',org)
        require(isinstance(org,str) and 0<len(org.strip())<=150,'Organisation name is required (max 150 characters)',400)
    return name.strip(),email.strip().lower(),org.strip()

def update_account(c,target,b):
    name,email,org=account_fields(b,target);uid=target['id']
    email_changed=email!=target['email']
    require(not c.execute('SELECT 1 FROM users WHERE email=? AND id<>?',(email,uid)).fetchone(),'Email address is already in use',409)
    c.execute('UPDATE users SET full_name=?,email=?,org_name=? WHERE id=?',(name,email,org,uid))
    if org!=target['org_name'] and target['role'] in ('employer','vendor'):
        table,key=('jobs','company') if target['role']=='employer' else ('courses','provider')
        for record in c.execute(f'SELECT id,data FROM {table} WHERE owner_id=?',(uid,)).fetchall():
            data=json.loads(record['data']);data[key]=org
            c.execute(f'UPDATE {table} SET data=? WHERE id=? AND owner_id=?',(json.dumps(data),record['id'],uid))
    if email_changed:c.execute('DELETE FROM sessions WHERE user_id=?',(uid,))
    return email_changed

def shared_about(raw):
    # Only explicitly shared, validated text is exported; never expose raw profile JSON.
    about=raw.get('about_me')
    return {'about_me':about} if raw.get('share_about_me') is True and isinstance(about,str) and about.strip() else {}

def business_profiles(c,kind):
    return {r['id']:{'org_name':r['org_name'],**shared_about(json.loads(r['profile']))}
            for r in c.execute("SELECT id,org_name,profile FROM users WHERE role=? AND status='active'",(kind,))}

def candidate_catalog(c,jobs,courses):
    employers=business_profiles(c,'employer');vendors=business_profiles(c,'vendor')
    return ([{**j,'business_profile':employers[j['owner_id']]} if j['owner_id'] in employers else j for j in jobs],
            [{**co,'business_profile':vendors[co['owner_id']]} if co['owner_id'] in vendors else co for co in courses])

def related_people(c,sql,uid):
    # The caller supplies a fixed owner-scoped JOIN. Never return the raw profile JSON.
    records=db.rows(c,sql,(uid,))
    for record in records:
        raw=json.loads(record.pop('candidate_profile'))
        active=record.pop('candidate_status')=='active'
        shared=active and raw.get('share_related_profile') is True
        profile={'full_name':record['full_name'],'email':record['email'],'professional_shared':shared}
        if shared:
            profile.update(headline=raw.get('headline',''),district=raw.get('district',''),
                preferred_work_mode=raw.get('preferred_work_mode',''),
                skills=[{'name':x['name'],'tier':x.get('tier','claimed')} for x in raw.get('skills',[])])
        if active:profile.update(shared_about(raw))
        record['person_profile']=profile
    return records

def application_details(records,jobs):
    # Only attach public listing fields to the current candidate's existing applications.
    # Include closed listings, which are deliberately excluded from recommendations.
    by_id={j['id']:j for j in jobs}
    for record in records:
        job=by_id.get(record['job_id'])
        if not job:continue
        detail={k:job.get(k) for k in ('title','company','sector','district','work_mode','salary_min_sgd','salary_max_sgd','summary')}
        detail['status']=job.get('status','active')
        detail['required_skills']=[x['name'] for x in job.get('required_skills',[])]
        record['job_details']=detail
        record['company_profile']=job.get('business_profile',{'org_name':record['company']})
    return records

def admin_user_profiles(c):
    # Explicitly project professional fields for the administrator workspace only.
    # Do not return raw profile JSON, credentials, financial or eligibility data.
    records=db.rows(c,'SELECT id,email,full_name,role,status,org_name,created_at,profile FROM users ORDER BY created_at DESC')
    for record in records:
        raw=json.loads(record.pop('profile'))
        if record['status']!='active' or record['role'] not in ('candidate','employer','vendor'):
            continue
        profile={k:raw.get(k,'') for k in ('headline','district')}
        if record['role']=='candidate':
            profile['preferred_work_mode']=raw.get('preferred_work_mode','')
            profile['skills']=[{'name':s['name'],'tier':s.get('tier','claimed')} for s in raw.get('skills',[])]
        profile.update(shared_about(raw))
        record['professional_profile']=profile
    return records

def talent_key(employer_id,candidate_id):
    # UUIDs are random; use an employer-scoped opaque reference, not a raw user ID.
    return hashlib.sha256(f"talent-v1:{employer_id}:{candidate_id}".encode()).hexdigest()

def discoverable_talent(c):
    return [u for u in map(db.user_dict,c.execute("SELECT * FROM users WHERE role='candidate' AND status='active'")) if u.get('discoverable') is True]

def talent_pool(c,uid,jobs):
    active=[j for j in jobs if j['owner_id']==uid and j.get('status','active')=='active']
    applied={(r['job_id'],r['user_id']) for r in c.execute('SELECT a.job_id,a.user_id FROM applications a JOIN jobs j ON j.id=a.job_id WHERE j.owner_id=?',(uid,))}
    invited={(r['job_id'],r['candidate_id']):r['status'] for r in c.execute('SELECT i.job_id,i.candidate_id,i.status FROM talent_invitations i JOIN jobs j ON j.id=i.job_id WHERE j.owner_id=?',(uid,))}
    profiles=[]
    for u in discoverable_talent(c):
        key=talent_key(uid,u['id']);public={k:u.get(k) for k in ('headline','preferred_work_mode','district')}
        public['skills']=[{'name':s['name'],'tier':s.get('tier','claimed')} for s in u.get('skills',[])]
        # Use existing weighted skills component only: total match includes private salary preferences.
        matches={}
        for j in active:
            ratio=matcher.evaluate_job_match(j,public,[])['breakdown']['skills']/75
            pair=(j['id'],u['id'])
            matches[str(j['id'])]={'score':round(ratio*100),'status':'Applied' if pair in applied else invited.get(pair,'Available')}
        profiles.append({'alias':'Talent '+key[:8],'talent_key':key,**public,'job_matches':matches})
    return profiles

def invitation_rows(c,uid,kind,jobs):
    where='j.owner_id=?' if kind=='employer' else 'i.candidate_id=?'
    records=db.rows(c,f"SELECT i.id,i.job_id,i.candidate_id,i.status,i.created_at,j.owner_id,e.status employer_status,e.org_name,u.status candidate_status,u.profile candidate_profile FROM talent_invitations i JOIN jobs j ON j.id=i.job_id JOIN users e ON e.id=j.owner_id JOIN users u ON u.id=i.candidate_id WHERE {where} ORDER BY i.id DESC",(uid,))
    by_id={j['id']:j for j in jobs};out=[]
    for r in records:
        j=by_id[r['job_id']];state=r['status']
        if state=='Pending' and (j.get('status','active')!='active' or r['employer_status']!='active' or r['candidate_status']!='active' or json.loads(r['candidate_profile']).get('discoverable') is not True):state='Unavailable'
        item={k:r[k] for k in ('id','job_id','created_at')};item.update(status=state,job_title=j['title'])
        if kind=='employer':item['alias']='Talent '+talent_key(uid,r['candidate_id'])[:8]
        else:
            item['company']=r['org_name'];item.update(application_details([item],jobs)[0])
        out.append(item)
    return out

def submit_application(c,u,job_id):
    j=get_one(c,'jobs',job_id);job=json.loads(j['data']);job['id']=j['id'];job['owner_id']=j['owner_id']
    require(job.get('status','active')=='active','This job is closed',409)
    require(get_one(c,'users',j['owner_id'])['status']=='active','Employer account is unavailable',409)
    require(not c.execute('SELECT 1 FROM applications WHERE user_id=? AND job_id=?',(u['id'],job_id)).fetchone(),'Already applied',409)
    score=matcher.evaluate_job_match(job,u,db.catalog(c,'courses'))['match_score']
    c.execute('INSERT INTO applications(user_id,job_id,match_score,created_at) VALUES(?,?,?,?)',(u['id'],job_id,score,db.now()))
    c.execute("UPDATE talent_invitations SET status='Applied' WHERE candidate_id=? AND job_id=? AND status='Pending'",(u['id'],job_id))
    db.notify(c,j['owner_id'],'New job application',job['title'])

def workspace(c,u):
    uid=u['id'];r=u['role'];jobs=db.catalog(c,'jobs');courses=db.catalog(c,'courses');out={'authenticated':True,'user':u,'notifications':db.rows(c,'SELECT * FROM notifications WHERE user_id=? ORDER BY id DESC LIMIT 100',(uid,))}
    if r=='candidate':
        jobs,courses=candidate_catalog(c,jobs,courses)
        out.update(matches=matcher.rank_jobs_for_user(jobs,u,courses),courses=[{**x,'subsidy':matcher.compute_course_subsidy(x,u)} for x in courses if x.get('status','active')=='active'],applications=application_details(db.rows(c,"SELECT a.*,json_extract(j.data,'$.title') job_title,json_extract(j.data,'$.company') company FROM applications a JOIN jobs j ON j.id=a.job_id WHERE a.user_id=? ORDER BY a.id DESC",(uid,)),jobs),bookings=db.rows(c,"SELECT b.*,json_extract(co.data,'$.title') course_title FROM bookings b JOIN courses co ON co.id=b.course_id WHERE b.user_id=? ORDER BY b.id DESC",(uid,)),alerts=db.rows(c,'SELECT * FROM alerts WHERE user_id=?',(uid,)))
        out['invitations']=invitation_rows(c,uid,'candidate',jobs)
    elif r=='employer':
        out.update(jobs=[j for j in jobs if j['owner_id']==uid],applications=related_people(c,"SELECT a.id,a.job_id,a.match_score,a.status,a.created_at,u.full_name,u.email,u.profile candidate_profile,u.status candidate_status,json_extract(j.data,'$.title') job_title FROM applications a JOIN jobs j ON j.id=a.job_id JOIN users u ON u.id=a.user_id WHERE j.owner_id=? AND u.role='candidate' ORDER BY a.id DESC",uid),rfqs=db.rows(c,'SELECT * FROM rfqs WHERE owner_id=? ORDER BY id DESC',(uid,)),quotes=db.rows(c,'SELECT q.*,u.org_name,r.title FROM quotes q JOIN rfqs r ON r.id=q.rfq_id JOIN users u ON u.id=q.vendor_id WHERE r.owner_id=? ORDER BY q.id DESC',(uid,)),candidates=talent_pool(c,uid,jobs),invitations=invitation_rows(c,uid,'employer',jobs))
        suppliers=business_profiles(c,'vendor')
        for quote in out['quotes']:
            quote['supplier_profile']=suppliers.get(quote['vendor_id'],{'org_name':quote['org_name']})
    elif r=='vendor':
        out.update(courses=[x for x in courses if x['owner_id']==uid],bookings=related_people(c,"SELECT b.*,u.full_name,u.email,u.profile candidate_profile,u.status candidate_status,json_extract(co.data,'$.title') course_title FROM bookings b JOIN courses co ON co.id=b.course_id JOIN users u ON u.id=b.user_id WHERE co.owner_id=? AND u.role='candidate' ORDER BY b.id DESC",uid),rfqs=db.rows(c,'SELECT r.*,u.org_name FROM rfqs r JOIN users u ON u.id=r.owner_id ORDER BY r.id DESC'),quotes=db.rows(c,'SELECT * FROM quotes WHERE vendor_id=?',(uid,)))
        employers=business_profiles(c,'employer')
        for request in out['rfqs']:
            request['business_profile']=employers.get(request['owner_id'],{'org_name':request['org_name']})
    else:
        out.update(users=admin_user_profiles(c),audit=db.audit_report(c),metrics={t:c.execute(f'SELECT COUNT(*) AS count FROM {t}').fetchone()['count'] for t in ('users','jobs','courses','applications','bookings','rfqs')})
    return out

class Handler(BaseHTTPRequestHandler):
    db_path=None
    server_version='SkillPulse/3.2'

    def client_ip(self):
        peer = self.client_address[0]

        if os.getenv('SKILLPULSE_ENV') != 'azure':
            return peer

        trusted_proxy = os.getenv(
            'SKILLPULSE_TRUSTED_PROXY_IP', ''
        )

        try:
            if ipaddress.ip_address(peer) != ipaddress.ip_address(trusted_proxy):
                return peer


            headers = getattr(self, 'headers', None)

            if headers is None:
                return peer

            values = headers.get_all('X-Real-IP', [])
            if len(values) != 1:
                return peer

            value = values[0].strip()

            if '%' in value:
                return peer

            return str(ipaddress.ip_address(value))

        except (ValueError, TypeError):
            return peer

    def log_message(self,fmt,*args):logging.info('%s %s',self.client_ip(),fmt%args)
    def respond(self,status,data,headers=None,ctype='application/json; charset=utf-8'):
        raw=json.dumps(data,ensure_ascii=False,allow_nan=False).encode() if ctype.startswith('application/json') else data
        self.send_response(status);self.send_header('Content-Type',ctype);self.send_header('Content-Length',str(len(raw)));self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('Referrer-Policy','no-referrer');self.send_header('X-Frame-Options','DENY');self.send_header('Content-Security-Policy',"default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
        for k,v in (headers or {}).items():self.send_header(k,v)
        self.end_headers();self.wfile.write(raw)
    def token(self):
        try:c=SimpleCookie(self.headers.get('Cookie',''));return c['sp_session'].value if 'sp_session' in c else None
        except Exception:return None
    def cookie(self,t,clear=False):return f'sp_session={t}; Path=/; HttpOnly; SameSite=Strict; Max-Age={0 if clear else 28800}'+('; Secure' if os.getenv('SKILLPULSE_SECURE_COOKIE')=='1' else '')


    def body(self):
        self.close_connection = True

        require(
            not self.headers.get_all('Transfer-Encoding', []),
            'Transfer encoding is not supported',
            400,
        )

        lengths = self.headers.get_all('Content-Length', [])

        require(
            len(lengths) == 1,
            'Exactly one Content-Length header required',
            400,
        )

        length = lengths[0].strip()

        require(
            re.fullmatch(r'[0-9]{1,7}', length),
            'Invalid request size',
            413,
        )

        n = int(length)

        require(
            0 < n <= 2_000_000,
            'Invalid request size',
            413,
        )

        raw = bytearray()
        deadline = time.monotonic() + 10
        previous_timeout = self.connection.gettimeout()

        try:
            while len(raw) < n:
                remaining_time = deadline - time.monotonic()

                require(
                    remaining_time > 0,
                    'Request body timeout',
                    408,
                )

                self.connection.settimeout(remaining_time)

                chunk = self.rfile.read1(
                    min(65536, n - len(raw))
                )

                require(
                    bool(chunk),
                    'Incomplete request body',
                    400,
                )

                raw.extend(chunk)

        except TimeoutError:
            raise APIError(408, 'Request body timeout') from None

        finally:
            self.connection.settimeout(previous_timeout)

        require(
            self.headers.get_all('X-SkillPulse-Request', []) == ['1'],
            'Request header required',
            403,
        )

        require(
            self.headers.get('Content-Type', '').split(';')[0]
            == 'application/json',
            'JSON required',
            415,
        )

        x = json.loads(raw)

        require(
            isinstance(x, dict),
            'JSON object required',
            400,
        )

        return x


    def handle_error(self,e):
        if isinstance(e,APIError):self.respond(e.status,{'error':str(e)})
        elif db.integrity_error(e):self.respond(409,{'error':'Record already exists or conflicts with existing data.'})
        elif isinstance(e,(ValueError,TypeError,KeyError,OverflowError)):self.respond(400,{'error':'Invalid input. Check the entered values.'})
        else:logging.error('Request failed (%s)',type(e).__name__);self.respond(500,{'error':'Unexpected server error'})
    def do_GET(self):
        p=urlparse(self.path).path
        try:
            assets={'/':('templates/index.html','text/html; charset=utf-8'),'/static/app.js':('static/app.js','application/javascript; charset=utf-8'),'/static/styles.css':('static/styles.css','text/css; charset=utf-8')}
            if p in assets:
                f,ct=assets[p];return self.respond(200,(BASE/f).read_bytes(),ctype=ct)
            if p=='/api/share/qr.png':
                target=os.getenv('SKILLPULSE_PUBLIC_URL') or f'http://{self.headers.get("Host","localhost:8080")}/'
                require(len(target)<=200 and urlparse(target).scheme in ('http','https') and urlparse(target).netloc,'Invalid sharing URL',400)
                return self.respond(200,qr_generator.render_qr_png_bytes(target,scale=5),ctype='image/png')
            if p=='/api/health':
                with db.connect(self.db_path) as c:c.execute('SELECT 1').fetchone()
                return self.respond(200,{'status':'ok','version':'3.2','database':'postgresql' if db.is_postgres(self.db_path) else 'sqlite'})
            with db.connect(self.db_path) as c:
                u=db.current_user(c,self.token())
                if p=='/api/bootstrap':return self.respond(200,workspace(c,u) if u else {'authenticated':False})
                require(u,'Please sign in',401)
                if p=='/api/audit':role(u,'admin');return self.respond(200,db.audit_report(c))
                if p=='/api/matches':
                    role(u,'candidate');q=parse_qs(urlparse(self.path).query)
                    jobs,courses=candidate_catalog(c,db.catalog(c,'jobs'),db.catalog(c,'courses'))
                    return self.respond(200,matcher.rank_jobs_for_user(jobs,u,courses,query=q.get('q',[''])[0]))
            if p=='/api/events':return self.events()
            raise APIError(404,'Endpoint not found')
        except (BrokenPipeError,ConnectionResetError):pass
        except Exception as e:self.handle_error(e)
    def events(self):
        # Only a content-free refresh signal is broadcast; data is fetched through scoped APIs.
        self.send_response(200);self.send_header('Content-Type','text/event-stream');self.send_header('Cache-Control','no-store');self.send_header('X-Accel-Buffering','no');self.end_headers();q=BUS.subscribe();token=self.token()
        try:
            self.wfile.write(b'event: refresh\ndata: {}\n\n');self.wfile.flush()
            while True:
                with db.connect(self.db_path) as c:
                    if not db.current_user(c,token):break
                try:q.get(timeout=12);self.wfile.write(b'event: refresh\ndata: {}\n\n')
                except __import__('queue').Empty:self.wfile.write(b': heartbeat\n\n')
                self.wfile.flush()
        except OSError:pass
        finally:BUS.unsubscribe(q)
    def do_POST(self):
        p=urlparse(self.path).path
        try:
            b=self.body();headers={};status=200
            with db.connect(self.db_path,write=True) as c:
                if p in ('/api/auth/register','/api/auth/login'):
                    key=self.client_ip();now=time.monotonic()
                    with RATE_LOCK:
                        if len(RATE)>10000:RATE.clear()
                        recent=[t for t in RATE.get(key,[]) if now-t<60];require(len(recent)<12,'Too many attempts. Try again in a minute.',429);RATE[key]=recent+[now]
                    email=textval(b.get('email'),254).lower();password=b.get('password','');require(isinstance(password,str) and len(password)<=128,'Invalid credentials',400)
                    if p.endswith('register'):
                        name=textval(b.get('full_name'),100);r=b.get('role');org=textval(b.get('org_name'),150);require(valid_email(email) and name and r in ('candidate','vendor','employer'),'Enter a valid name, email and account type',400);require(r=='candidate' or org,'Organisation name is required',400);check_password(password)
                        db.new_user(c,email,password,name,r,org);result={'message':'Account created. Sign in now.' if r=='candidate' else 'Account created. An administrator must approve it before sign-in.'};status=201
                    else:
                        row=c.execute('SELECT * FROM users WHERE email=?',(email,)).fetchone();require(row and db.verify(password,row['password_hash']),'Incorrect email or password',401);require(row['status']=='active','Account is pending approval or disabled',403);t=db.issue_session(c,row['id']);db.audit(c,row['id'],'LOGIN','Account signed in');headers['Set-Cookie']=self.cookie(t);result={'ok':True}
                elif p=='/api/auth/logout':
                    t=self.token();u=db.current_user(c,t)
                    if t:c.execute('DELETE FROM sessions WHERE token_hash=?',(db.token_hash(t),))
                    if u:db.audit(c,u['id'],'LOGOUT','Session revoked')
                    headers['Set-Cookie']=self.cookie('',True);result={'ok':True}
                else:
                    u=db.current_user(c,self.token());require(u,'Please sign in',401);result=self.mutate(c,u,p,b)
                    if result.get('reauthenticate'):headers['Set-Cookie']=self.cookie('',True)
            BUS.publish('REFRESH','Refresh','');self.respond(status,result,headers)
        except Exception as e:self.handle_error(e)
    def confirm_account_password(self,c,u,b):
        # Rate-limit sensitive verification by account and source IP, not by target account.
        now=time.monotonic();keys=(('account',u['id']),('ip',self.client_ip()))
        with RATE_LOCK:
            for key,values in list(ACCOUNT_RATE.items()):
                if not values or values[-1]<=now-60:ACCOUNT_RATE.pop(key,None)
            limits=(6,20)
            recent=[[t for t in ACCOUNT_RATE.get(key,[]) if t>now-60] for key in keys]
            require(all(len(values)<limit for values,limit in zip(recent,limits)),'Too many attempts. Try again in a minute.',429)
            require(len(ACCOUNT_RATE)<10000,'Too many attempts. Try again in a minute.',429)
            for key,values in zip(keys,recent):ACCOUNT_RATE[key]=values+[now]
        password=b.get('current_password')
        require(isinstance(password,str) and 0<len(password)<=128 and db.verify(password,get_one(c,'users',u['id'])['password_hash']),'Incorrect current password',403)

    def mutate(self,c,u,p,b):
        uid=u['id'];action=None;detail='';result={'ok':True}
        if p=='/api/account/profile':
            self.confirm_account_password(c,u,b)
            changed=update_account(c,get_one(c,'users',uid),b)
            result={'ok':True,'reauthenticate':changed,'message':'Profile updated. Sign in with your new email.' if changed else 'Profile updated.'}
            action='ACCOUNT_PROFILE_UPDATED';detail=uid
        elif p=='/api/account/password':
            self.confirm_account_password(c,u,b)
            new=b.get('new_password');check_password(new)
            require(new==b.get('confirm_password'),'Passwords do not match',400)
            require(new!=b.get('current_password'),'Choose a different password',400)
            c.execute('UPDATE users SET password_hash=? WHERE id=?',(db.password_hash(new),uid))
            c.execute('DELETE FROM sessions WHERE user_id=?',(uid,))
            result={'ok':True,'reauthenticate':True,'message':'Password changed. Please sign in again.'}
            action='ACCOUNT_PASSWORD_CHANGED';detail=uid
        elif (m:=re.fullmatch(r'/api/admin/users/([a-f0-9]+)/profile',p)):
            role(u,'admin');target=get_one(c,'users',m[1]);require(target['role']!='admin','Admin accounts cannot be changed here',403)
            self.confirm_account_password(c,u,b)
            update_account(c,target,b);action='ADMIN_PROFILE_UPDATED';detail=target['id'];result={'ok':True,'message':'User profile updated.'}
        elif p=='/api/profile':
            allowed={'headline':150,'district':80,'theme':10};profile=json.loads(get_one(c,'users',uid)['profile'])
            for k,n in allowed.items():
                if k in b:profile[k]=textval(b[k],n)
            if 'about_me' in b or 'share_about_me' in b:
                role(u,'candidate','employer','vendor')
                if 'about_me' in b:
                    about=b['about_me']
                    require(isinstance(about,str) and len(about)<=3000,'About me must be text up to 3,000 characters',400)
                    profile['about_me']=about.strip()
                if 'share_about_me' in b:
                    require(isinstance(b['share_about_me'],bool),'Invalid About me sharing preference',400)
                    profile['share_about_me']=b['share_about_me']
            if u['role']=='candidate':
                if 'skills' in b:
                    old={s['name'].lower():s for s in profile['skills']};profile['skills']=[old.get(s.lower(),{'name':s,'tier':'claimed','category':'core'}) for s in skills(b['skills'])]
                for k,lo,hi in [('age',18,100),('target_salary_sgd',0,100000),('skillsfuture_credit_sgd',0,100000),('levelup_credit_sgd',0,100000)]:
                    if k in b:profile[k]=number(b[k],lo,hi)
                if b.get('residency') in ('SC','PR','Other','Unknown'):profile['residency']=b['residency']
                if b.get('preferred_work_mode') in ('Hybrid','Remote','On-site'):profile['preferred_work_mode']=b['preferred_work_mode']
                if 'discoverable' in b:
                    profile['discoverable']=b['discoverable'] is True
                    if not profile['discoverable']:
                        c.execute("UPDATE talent_invitations SET status='Cancelled' WHERE candidate_id=? AND status='Pending'",(uid,))
                if 'share_related_profile' in b:profile['share_related_profile']=b['share_related_profile'] is True
            c.execute('UPDATE users SET profile=? WHERE id=?',(json.dumps(profile),uid));action='PROFILE_UPDATED'


        elif p == '/api/resume/upload':
            role(u, 'candidate')

            require(
                isinstance(b.get('filename'), str),
                'Invalid resume filename',
                400,
            )

            filename = Path(
                textval(b.get('filename'), 120)
            ).name

            require(
                Path(filename).suffix.lower()
                in ('.txt', '.md', '.docx', '.pdf'),
                'Use TXT, MD, DOCX or PDF',
                400,
            )

            encoded = b.get('content_base64')

            require(
                isinstance(encoded, str) and bool(encoded),
                'Invalid resume content',
                400,
            )

            try:
                raw = base64.b64decode(
                    encoded,
                    validate=True,
                )
            except ValueError:
                raise APIError(
                    400,
                    'Invalid resume encoding',
                ) from None

            require(
                0 < len(raw) <= resume_parser.MAX_RESUME_BYTES,
                'Resume must be under 1 MB',
                400,
            )

            try:
                txt = resume_parser.extract_text_from_bytes(
                    filename,
                    raw,
                )
            except ValueError:
                raise APIError(
                    400,
                    'Invalid, unsupported or oversized resume document',
                ) from None

            scan = resume_parser.scan_resume_text(
                filename,
                txt,
            )

            profile = json.loads(
                get_one(c, 'users', uid)['profile']
            )

            merged = {
                x['name'].lower(): x
                for x in profile['skills']
            }

            merged.update({
                x['name'].lower(): x
                for x in scan['extracted_skills']
            })

            profile['skills'] = list(
                merged.values()
            )[:100]

            c.execute(
                'UPDATE users SET profile=? WHERE id=?',
                (json.dumps(profile), uid),
            )

            action = 'RESUME_SCANNED'
            detail = (
                f"{len(scan['extracted_skills'])} "
                "skills detected"
            )

            result = {
                'scan': {
                    'extracted_skills':
                        scan['extracted_skills'],
                    'pii_redacted_count':
                        scan['pii_redacted_count'],
                }
            }



        elif p=='/api/jobs':
            role(u,'employer');j=job_fields(b,u);j['status']='active';title=j['title'];req=[x['name'] for x in j['required_skills']]
            jid=c.execute('INSERT INTO jobs(owner_id,data) VALUES(?,?) RETURNING id',(uid,json.dumps(j))).fetchone()['id'];j['id']=jid;courses=db.catalog(c,'courses')
            for a in c.execute("SELECT a.*,u.profile,u.status FROM alerts a JOIN users u ON u.id=a.user_id WHERE u.status='active'").fetchall():
                score=matcher.evaluate_job_match(j,json.loads(a['profile']),courses)['match_score'];hay=(title+' '+j['sector']+' '+ ' '.join(req)).lower()
                if a['keyword'].lower() in hay and score>=a['min_score']:db.notify(c,a['user_id'],f'New match: {title}',f'{score}% match · {u["org_name"]}')
            action='JOB_PUBLISHED';detail=title
        elif (m:=re.fullmatch(r'/api/jobs/(\d+)/(edit|status)',p)):
            role(u,'employer');row=get_one(c,'jobs',int(m[1]));require(row['owner_id']==uid)
            job=json.loads(row['data'])
            if m[2]=='edit':
                job=job_fields(b,u,job);action='JOB_UPDATED'
            else:
                state=b.get('status');require(state in ('active','closed'),'Invalid job status',400)
                job['status']=state;action='JOB_STATUS_CHANGED'
            c.execute('UPDATE jobs SET data=? WHERE id=? AND owner_id=?',(json.dumps(job),row['id'],uid))
            detail=f"{row['id']} ({job.get('status','active')})"
        elif p=='/api/talent/invite':
            role(u,'employer')
            job_id=b.get('job_id');key=b.get('talent_key')
            require(type(job_id) is int and 0<job_id<=2147483647 and isinstance(key,str) and re.fullmatch(r'[a-f0-9]{64}',key),'Invalid invitation',400)
            j=get_one(c,'jobs',job_id);require(j['owner_id']==uid)
            job=json.loads(j['data']);require(job.get('status','active')=='active','This job is closed',409)
            candidate=next((x for x in discoverable_talent(c) if secrets.compare_digest(talent_key(uid,x['id']),key)),None)
            require(candidate,'Talent profile unavailable',404);cid=candidate['id']
            require(not c.execute('SELECT 1 FROM applications WHERE job_id=? AND user_id=?',(job_id,cid)).fetchone(),'Candidate has already applied',409)
            require(not c.execute('SELECT 1 FROM talent_invitations WHERE job_id=? AND candidate_id=?',(job_id,cid)).fetchone(),'Invitation already sent',409)
            cutoff=db.now()[:10]+'T00:00:00+00:00'
            count=c.execute('SELECT COUNT(*) AS count FROM talent_invitations i JOIN jobs j ON j.id=i.job_id WHERE j.owner_id=? AND i.created_at>=?',(uid,cutoff)).fetchone()['count']
            require(count<20,'Daily invitation limit reached (20)',429)
            iid=c.execute('INSERT INTO talent_invitations(job_id,candidate_id,created_at) VALUES(?,?,?) RETURNING id',(job_id,cid,db.now())).fetchone()['id']
            db.notify(c,cid,'Invitation to apply',f"{u['org_name']} invited you to apply for {job['title']}. Open My activity to review and respond.")
            action='TALENT_INVITED';detail=str(iid);result={'ok':True,'message':'Invitation sent.'}
        elif (m:=re.fullmatch(r'/api/talent/invitations/(\d+)/(apply|decline)',p)):
            role(u,'candidate')
            invite=c.execute('SELECT * FROM talent_invitations WHERE id=? AND candidate_id=?',(int(m[1]),uid)).fetchone()
            require(invite,'Invitation not found',404);require(invite['status']=='Pending','Invitation already resolved',409)
            if m[2]=='apply':
                require(u.get('discoverable') is True,'Invitation is no longer available',409)
                require(b.get('consent') is True,'Confirm consent to share application details',400)
                submit_application(c,u,invite['job_id']);action='INVITATION_APPLIED'
            else:
                c.execute("UPDATE talent_invitations SET status='Declined' WHERE id=?",(invite['id'],));action='INVITATION_DECLINED'
            detail=str(invite['id'])
        elif p=='/api/apply':
            role(u,'candidate');require(b.get('consent') is True,'Confirm consent to share application details',400)
            submit_application(c,u,int(b['job_id']));action='JOB_APPLIED';detail=str(b['job_id'])
        elif p=='/api/courses':
            role(u,'vendor');co,seats=course_fields(b,u);co['status']='active'
            c.execute('INSERT INTO courses(owner_id,data,seats_total) VALUES(?,?,?)',(uid,json.dumps(co),seats));action='COURSE_PUBLISHED';detail=co['title']
        elif (m:=re.fullmatch(r'/api/courses/(\d+)/(edit|status)',p)):
            role(u,'vendor');row=get_one(c,'courses',int(m[1]));require(row['owner_id']==uid)
            co=json.loads(row['data']);seats=row['seats_total']
            if m[2]=='edit':
                co,seats=course_fields(b,u,co)
                require(seats>=row['seats_filled'],'Total seats cannot be below confirmed bookings',409)
                action='COURSE_UPDATED'
            else:
                state=b.get('status');require(state in ('active','closed'),'Invalid course status',400)
                co['status']=state;action='COURSE_STATUS_CHANGED'
            c.execute('UPDATE courses SET data=?,seats_total=? WHERE id=? AND owner_id=?',(json.dumps(co),seats,row['id'],uid))
            detail=f"{row['id']} ({co.get('status','active')})"
        elif p=='/api/book':
            role(u,'candidate');require(b.get('consent') is True,'Confirm consent to share booking details',400);co=get_one(c,'courses',int(b['course_id']));data=json.loads(co['data']);require(data.get('status','active')=='active','This course is closed',409);require(co['seats_filled']<co['seats_total'],'Course is full',409);fee=matcher.compute_course_subsidy(data,u)['net_out_of_pocket_sgd'];c.execute('INSERT INTO bookings(user_id,course_id,estimated_fee,created_at) VALUES(?,?,?,?)',(uid,co['id'],fee,db.now()));db.notify(c,co['owner_id'],'New course booking',data['title']);action='COURSE_BOOKED';detail=str(co['id'])
        elif (m:=re.fullmatch(r'/api/applications/(\d+)/status',p)):
            role(u,'employer');a=get_one(c,'applications',int(m[1]));j=get_one(c,'jobs',a['job_id']);require(j['owner_id']==uid);s=b.get('status');require(s in ('Submitted','Shortlisted','Offer extended','Rejected'),'Invalid status',400);c.execute('UPDATE applications SET status=? WHERE id=?',(s,a['id']));db.notify(c,a['user_id'],'Application update',f"{json.loads(j['data'])['title']}: {s}");action='APPLICATION_UPDATED';detail=str(a['id'])
        elif (m:=re.fullmatch(r'/api/bookings/(\d+)/status',p)):
            role(u,'vendor');a=get_one(c,'bookings',int(m[1]));co=get_one(c,'courses',a['course_id']);require(co['owner_id']==uid);s=b.get('status');require(s in ('Pending','Confirmed','Waitlisted','Rejected'),'Invalid status',400);delta=int(s=='Confirmed')-int(a['status']=='Confirmed');require(co['seats_filled']+delta<=co['seats_total'],'No remaining seats',409);c.execute('UPDATE courses SET seats_filled=seats_filled+? WHERE id=?',(delta,co['id']));c.execute('UPDATE bookings SET status=? WHERE id=?',(s,a['id']));db.notify(c,a['user_id'],'Booking update',f"{json.loads(co['data'])['title']}: {s}");action='BOOKING_UPDATED';detail=str(a['id'])
        elif p=='/api/rfqs':
            role(u,'employer');title=textval(b.get('title'));require(title,'RFQ title required',400)
            description=b.get('description','');require(isinstance(description,str) and len(description)<=3000,'RFQ description must be text up to 3,000 characters',400)
            c.execute('INSERT INTO rfqs(owner_id,title,category,units,budget,created_at,description) VALUES(?,?,?,?,?,?,?)',(uid,title,textval(b.get('category')),int(number(b.get('units'),1,100000)),number(b.get('budget'),0,100000000),db.now(),description.strip()));action='RFQ_CREATED';detail=title
        elif (m:=re.fullmatch(r'/api/rfqs/(\d+)/quote',p)):
            role(u,'vendor');r=get_one(c,'rfqs',int(m[1]));c.execute('INSERT INTO quotes(rfq_id,vendor_id,amount,notes,created_at) VALUES(?,?,?,?,?) ON CONFLICT(rfq_id,vendor_id) DO UPDATE SET amount=excluded.amount,notes=excluded.notes,created_at=excluded.created_at',(r['id'],uid,number(b.get('amount'),1,100000000),textval(b.get('notes'),3000),db.now()));db.notify(c,r['owner_id'],'Supplier quote received',r['title']);action='QUOTE_SUBMITTED';detail=str(r['id'])
        elif p=='/api/alerts':
            role(u,'candidate');c.execute('INSERT INTO alerts(user_id,keyword,min_score) VALUES(?,?,?)',(uid,textval(b.get('keyword'),100),int(number(b.get('min_score'),0,100))));action='ALERT_CREATED'
        elif (m:=re.fullmatch(r'/api/alerts/(\d+)/delete',p)):
            role(u,'candidate');require(c.execute('DELETE FROM alerts WHERE id=? AND user_id=?',(int(m[1]),uid)).rowcount,'Alert not found',404);action='ALERT_DELETED'
        elif p=='/api/notifications/read':c.execute('UPDATE notifications SET is_read=1 WHERE user_id=?',(uid,))
        elif (m:=re.fullmatch(r'/api/admin/users/([a-f0-9]+)/status',p)):
            role(u,'admin');target=get_one(c,'users',m[1]);require(target['role']!='admin','Admin accounts cannot be changed here',403);s=b.get('status');require(s in ('active','disabled','pending'),'Invalid status',400);c.execute('UPDATE users SET status=? WHERE id=?',(s,target['id']));c.execute('DELETE FROM sessions WHERE user_id=?',(target['id'],));action='ACCOUNT_STATUS_CHANGED';detail=f"{target['id']} -> {s}"
        else:raise APIError(404,'Endpoint not found')
        if action:db.audit(c,uid,action,detail)
        return result

def create_admin(path,email,password):
    check_password(password);require(valid_email(email),'Invalid email',400)
    with db.connect(path,write=True) as c:db.new_user(c,email.lower(),password,'System Administrator','admin',status='active')
def seed_demo(path,password):
    check_password(password);catalog=json.loads((BASE/'sample_catalog.json').read_text())
    with db.connect(path,write=True) as c:
        require(not c.execute('SELECT 1 FROM users WHERE email LIKE ? LIMIT 1',('%@demo.skillpulse.test',)).fetchone(),'Demo already exists',409)
        ids={r:db.new_user(c,f'{r}@demo.skillpulse.test',password,n,r,org,status='active') for r,n,org in [('candidate','Demo Job Seeker',''),('employer','Demo Employer','Example Talent Pte Ltd'),('vendor','Demo Training Provider','Example Training Academy'),('admin','Demo Administrator','')]}
        profile=json.loads(get_one(c,'users',ids['candidate'])['profile']);profile.update(skills=[{'name':s,'tier':'claimed','category':'core'} for s in ['Python','Docker','Azure','CI/CD']],headline='Cloud & DevOps learner',discoverable=True);c.execute('UPDATE users SET profile=? WHERE id=?',(json.dumps(profile),ids['candidate']))
        for j in catalog['jobs']:
            j['company']='Example Talent Pte Ltd';c.execute('INSERT INTO jobs(owner_id,data) VALUES(?,?)',(ids['employer'],json.dumps(j)))
        for co in catalog['courses']:
            co['provider']='Example Training Academy';seats=co.pop('seats_total');c.execute('INSERT INTO courses(owner_id,data,seats_total) VALUES(?,?,?)',(ids['vendor'],json.dumps(co),seats))
        db.audit(c,ids['admin'],'DEMO_SEEDED','Sample catalogue loaded')
def create_server(host='127.0.0.1',port=8080,db_path=None):
    sm.validate_web_security()
    db.init_db(db_path)
    class BoundHandler(Handler):pass
    BoundHandler.db_path=db_path
    server=ThreadingHTTPServer((host,port),BoundHandler);server.daemon_threads=True;return server

def main():
    p=argparse.ArgumentParser();p.add_argument('--host',default=os.getenv('HOST','127.0.0.1'));p.add_argument('--port',type=int,default=int(os.getenv('PORT','8080')));p.add_argument('--db',default=None,help='Local mode only: optional database path or URL; forbidden in Azure mode');p.add_argument('--create-admin',metavar='EMAIL');p.add_argument('--demo',action='store_true');a=p.parse_args()
    try:
        sm.validate_web_security()
        if sm.environment() == 'azure' and a.demo:
            raise sm.CloudConfigurationError('Demo seeding is disabled in Azure mode; use --create-admin.')
        if a.create_admin or a.demo: db.init_db(a.db)
        else: s=create_server(a.host,a.port,a.db)
    except sm.CloudConfigurationError as e:
        p.exit(1, f'Startup failed: {e}\n')
    if a.create_admin or a.demo:
        password=getpass.getpass('Choose a password (12+ characters): ')
        if a.create_admin:create_admin(a.db,a.create_admin,password);print('Admin created.')
        else:seed_demo(a.db,password);print('Demo accounts created: candidate, vendor, employer, admin @demo.skillpulse.test')
        return
    logging.basicConfig(level=logging.INFO);print(f'SkillPulse SG: http://{a.host}:{a.port}',flush=True)
    try:s.serve_forever()
    except KeyboardInterrupt:pass
    finally:s.server_close()
if __name__=='__main__':main()
