import os, base64, json, tempfile, threading, unittest, urllib.request, urllib.error, http.cookiejar, sqlite3
from pathlib import Path
import app, database as db

class Client:
    def __init__(self,url):
        self.url=url;self.opener=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
    def call(self,p,data=None,header=True):
        h={'Content-Type':'application/json'}
        if header:h['X-SkillPulse-Request']='1'
        req=urllib.request.Request(self.url+p,data=None if data is None else json.dumps(data).encode(),headers=h)
        try:r=self.opener.open(req,timeout=5)
        except urllib.error.HTTPError as e:r=e
        with r:return r.status,json.loads(r.read())
    def login(self,role):return self.call('/api/auth/login',{'email':role+'@demo.skillpulse.test','password':PW})
    def ws(self):return self.call('/api/bootstrap')[1]
PW='Test-only-Password-2026!'
class Integration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory();cls.path=Path(cls.tmp.name)/'test.db'
        # Use a dedicated, empty disposable database, never a real deployment.
        if os.getenv('SKILLPULSE_TEST_DATABASE_URL'):
            cls.path=os.environ['SKILLPULSE_TEST_DATABASE_URL']
            if not db.is_postgres(cls.path): raise ValueError('Expected PostgreSQL test URL')
        db.init_db(cls.path)
        with db.connect(cls.path) as c:
            if c.execute('SELECT COUNT(*) AS count FROM users').fetchone()['count']:
                raise RuntimeError('Test database must be empty; refusing to alter existing users')
        app.seed_demo(cls.path,PW)
        cls.server=app.create_server('127.0.0.1',0,cls.path);cls.thread=threading.Thread(target=cls.server.serve_forever,daemon=True);cls.thread.start();cls.url=f'http://127.0.0.1:{cls.server.server_port}'
        cls.clients={r:Client(cls.url) for r in ('candidate','vendor','employer','admin')}
        for r,c in cls.clients.items():assert c.login(r)[0]==200
    @classmethod
    def tearDownClass(cls):cls.server.shutdown();cls.server.server_close();cls.thread.join();cls.tmp.cleanup()
    def test_00_health(self):
        status, health = Client(self.url).call('/api/health')
        self.assertEqual(status, 200)
        self.assertEqual(health['version'], '3.2')
        self.assertEqual(health['database'], 'postgresql' if db.is_postgres(self.path) else 'sqlite')
    def test_01_auth(self):
        c=Client(self.url);self.assertFalse(c.ws()['authenticated']);self.assertEqual(c.call('/api/jobs',{})[0],401);self.assertEqual(c.call('/api/auth/register',{'email':'x@example.test','password':PW,'full_name':'X','role':'admin'})[0],400);self.assertEqual(c.call('/api/auth/register',{'email':'other@example.test','password':PW,'full_name':'Other','role':'employer','org_name':'Other Company'})[0],201);self.assertEqual(c.call('/api/auth/login',{'email':'other@example.test','password':PW})[0],403);self.assertEqual(c.call('/api/auth/login',{'email':'other@example.test','password':'bad'})[0],401)
        a=self.clients['admin'];uid=next(u['id'] for u in a.ws()['users'] if u['email']=='other@example.test');self.assertEqual(a.call(f'/api/admin/users/{uid}/status',{'status':'active'})[0],200);self.assertEqual(c.call('/api/auth/login',{'email':'other@example.test','password':PW})[0],200);self.other=c;Integration.other=c
        self.assertEqual(self.clients['candidate'].call('/api/profile',{'role':'admin','status':'active'})[0],200);self.assertEqual(self.clients['candidate'].ws()['user']['role'],'candidate');self.assertEqual(self.clients['candidate'].call('/api/audit')[0],403);self.assertEqual(self.clients['candidate'].call('/api/profile',{},False)[0],403)


    def test_01b_request_body_rejections(self):
        client = self.clients['candidate']
        original_user = client.ws()['user']

        for attempt in range(20):
            with self.subTest(attempt=attempt + 1):
                status, result = client.call(
                    '/api/profile',
                    {
                        'role': 'admin',
                        'status': 'disabled',
                    },
                    False,
                )

                self.assertEqual(status, 403)
                self.assertEqual(
                    result['error'],
                    'Request header required',
                )

        current_user = client.ws()['user']

        self.assertEqual(
            current_user['role'],
            original_user['role'],
        )

        self.assertEqual(
            current_user['status'],
            original_user['status'],
        )

        self.assertEqual(
            current_user['role'],
            'candidate',
        )



    def test_02_matching_and_resume(self):
        c=self.clients['candidate'];self.assertGreater(len(c.ws()['matches']),0);self.assertNotIn('users',c.ws());self.assertNotIn('audit',c.ws());self.assertEqual(c.call('/api/jobs',{})[0],403);self.assertEqual(c.call('/api/profile',{'skills':'Python, Docker, Azure','residency':'SC','age':42,'skillsfuture_credit_sgd':100})[0],200);status,result=c.call('/api/resume/upload',{'filename':'resume.txt','content_base64':base64.b64encode(b'Terraform Kubernetes Python test@example.test').decode()});self.assertEqual(status,200);self.assertGreaterEqual(result['scan']['pii_redacted_count'],1);self.assertIn('Terraform',[s['name'] for s in c.ws()['user']['skills']]);self.assertNotIn('password_hash',c.ws()['user']);self.assertEqual(c.call('/api/alerts',{'keyword':'Terraform','min_score':0})[0],200)


    def test_02b_resume_upload_rejections(self):
        import io
        import zipfile

        client = self.clients['candidate']
        original_skills = client.ws()['user']['skills']

        archive = io.BytesIO()

        with zipfile.ZipFile(archive, 'w') as z:
            z.writestr('other.txt', 'Python')

        def encode(raw):
            return base64.b64encode(raw).decode()

        cases = [
            (
                'malformed DOCX',
                'resume.docx',
                encode(b'Not a ZIP file'),
            ),
            (
                'missing document XML',
                'resume.docx',
                encode(archive.getvalue()),
            ),
            (
                'fake PDF',
                'resume.pdf',
                encode(b'Python Terraform'),
            ),
            (
                'incomplete PDF',
                'resume.pdf',
                encode(b'%PDF-1.7\nPython'),
            ),
            (
                'invalid UTF-8',
                'resume.txt',
                encode(b'\xff\xfe\x00'),
            ),
            (
                'oversized extracted text',
                'resume.txt',
                encode(b'x' * 200001),
            ),
            (
                'oversized file',
                'resume.txt',
                encode(b'x' * 1000001),
            ),
            (
                'unsupported extension',
                'resume.exe',
                encode(b'Python'),
            ),
            (
                'invalid Base64',
                'resume.txt',
                '!!!invalid!!!',
            ),
            (
                'empty file',
                'resume.txt',
                '',
            ),
            (
                'non-string content',
                'resume.txt',
                12345,
            ),
            (
                'non-string filename',
                12345,
                encode(b'Python'),
            ),
        ]

        for label, filename, encoded in cases:
            with self.subTest(case=label):
                status, result = client.call(
                    '/api/resume/upload',
                    {
                        'filename': filename,
                        'content_base64': encoded,
                    },
                )

                self.assertEqual(status, 400)
                self.assertIn('error', result)
                self.assertNotIn('scan', result)

        self.assertEqual(
            client.ws()['user']['skills'],
            original_skills,
        )

        payload = {
            'filename': 'resume.txt',
            'content_base64': encode(b'Python'),
        }

        for account_role in ('admin', 'employer', 'vendor'):
            with self.subTest(role=account_role):
                status, _ = self.clients[account_role].call(
                    '/api/resume/upload',
                    payload,
                )
                self.assertEqual(status, 403)

        status, _ = Client(self.url).call(
            '/api/resume/upload',
            payload,
        )

        self.assertEqual(status, 401)

    def test_02c_valid_docx_upload(self):
        import io
        import zipfile

        xml = (
            '<w:document xmlns:w="http://schemas.'
            'openxmlformats.org/wordprocessingml/'
            '2006/main">'
            '<w:body><w:p><w:r>'
            '<w:t>FastAPI Power BI test@example.test</w:t>'
            '</w:r></w:p></w:body>'
            '</w:document>'
        )

        archive = io.BytesIO()

        with zipfile.ZipFile(
            archive,
            'w',
            compression=zipfile.ZIP_DEFLATED,
        ) as z:
            z.writestr('word/document.xml', xml)

        client = self.clients['candidate']

        status, result = client.call(
            '/api/resume/upload',
            {
                'filename': 'resume.docx',
                'content_base64': base64.b64encode(
                    archive.getvalue()
                ).decode(),
            },
        )

        self.assertEqual(status, 200)

        self.assertGreaterEqual(
            result['scan']['pii_redacted_count'],
            1,
        )

        detected = {
            skill['name']
            for skill in result['scan']['extracted_skills']
        }

        self.assertIn('FastAPI', detected)
        self.assertIn('Power BI', detected)

        profile_skills = {
            skill['name']
            for skill in client.ws()['user']['skills']
        }

        self.assertIn('FastAPI', profile_skills)
        self.assertIn('Power BI', profile_skills)

        self.assertNotIn(
            'test@example.test',
            json.dumps(result),
        )

        self.assertNotIn('preview', result['scan'])
        self.assertNotIn('filename', result['scan'])


    def test_03_jobs_and_ownership(self):
        e=self.clients['employer'];c=self.clients['candidate'];payload={'title':'Test Terraform Engineer','sector':'IT','district':'Central','work_mode':'Hybrid','salary_min_sgd':3000,'salary_max_sgd':5000,'summary':'Test job','skills':'Terraform, Python'};self.assertEqual(e.call('/api/jobs',payload)[0],200);job=next(j for j in e.ws()['jobs'] if j['title']==payload['title']);self.assertTrue(any('New match:' in n['title'] for n in c.ws()['notifications']));self.assertEqual(c.call('/api/apply',{'job_id':job['id']})[0],400);self.assertEqual(c.call('/api/apply',{'job_id':job['id'],'consent':True})[0],200);self.assertEqual(c.call('/api/apply',{'job_id':job['id'],'consent':True})[0],409);a=e.ws()['applications'][0];self.assertEqual(self.other.ws()['applications'],[]);self.assertEqual(self.other.call(f'/api/applications/{a["id"]}/status',{'status':'Shortlisted'})[0],403);self.assertEqual(e.call(f'/api/applications/{a["id"]}/status',{'status':'Shortlisted'})[0],200);self.assertEqual(c.ws()['applications'][0]['status'],'Shortlisted')
    def test_04_courses_and_bookings(self):
        v=self.clients['vendor'];c=self.clients['candidate'];self.assertEqual(v.call('/api/courses',{'title':'Test Terraform Course','skills':'Terraform','duration':'2 days','next_intake':'2027-01-15','full_fee_sgd':1000,'seats_total':1,'levelup_eligible':True})[0],200);co=v.ws()['courses'][0];self.assertEqual(c.call('/api/book',{'course_id':co['id'],'consent':True})[0],200);b=v.ws()['bookings'][0];self.assertEqual(self.clients['employer'].call(f'/api/bookings/{b["id"]}/status',{'status':'Confirmed'})[0],403);self.assertEqual(v.call(f'/api/bookings/{b["id"]}/status',{'status':'Confirmed'})[0],200);self.assertEqual(v.ws()['courses'][0]['seats_filled'],1);self.assertEqual(v.call(f'/api/bookings/{b["id"]}/status',{'status':'Confirmed'})[0],200);self.assertEqual(v.ws()['courses'][0]['seats_filled'],1);self.assertEqual(v.call(f'/api/bookings/{b["id"]}/status',{'status':'Waitlisted'})[0],200);self.assertEqual(v.ws()['courses'][0]['seats_filled'],0)
    def test_04a_course_management(self):
        v,c,a,e=(self.clients[r] for r in ('vendor','candidate','admin','employer'))
        with app.RATE_LOCK:app.RATE.clear()
        with db.connect(self.path,write=True) as conn:
            db.new_user(conn,'course-other-vendor@example.test',PW,'Other vendor','vendor','Other Academy','active')
            db.new_user(conn,'course-other-candidate@example.test',PW,'Other learner','candidate','','active')
        other=Client(self.url);learner=Client(self.url)
        self.assertEqual(other.call('/api/auth/login',{'email':'course-other-vendor@example.test','password':PW})[0],200)
        self.assertEqual(learner.call('/api/auth/login',{'email':'course-other-candidate@example.test','password':PW})[0],200)
        description='## Course Overview\n\n- **Kubernetes**\n- <script>alert(1)</script>'
        payload={'title':'Course management test','skills':'CourseOnlySkill','duration':'3 days',
                 'next_intake':'2027-01-20','full_fee_sgd':1000,'seats_total':3,'description':description,
                 'levelup_eligible':True,'wsg_ccp':True}
        for bad in ({'description':'x'*3001},{'description':[]},{'seats_total':2.5},{'next_intake':'2027-02-29'},{'next_intake':'January'},{'next_intake':''},{'next_intake':None},{'next_intake':'2027-1-2'}):
            self.assertEqual(v.call('/api/courses',{**payload,**bad})[0],400)
        self.assertEqual(v.call('/api/courses',payload)[0],200)
        co=next(x for x in v.ws()['courses'] if x['title']==payload['title']);cid=co['id'];path=f'/api/courses/{cid}'
        self.assertEqual(co['description'],description);self.assertEqual(co['status'],'active');self.assertEqual(co['next_intake'],'2027-01-20')
        self.assertEqual(next(x for x in c.ws()['courses'] if x['id']==cid)['description'],description)
        job={'title':'Course recommendation test','sector':'IT','district':'Any','work_mode':'Hybrid','salary_min_sgd':3000,'salary_max_sgd':5000,'summary':'Test','skills':'CourseOnlySkill'}
        self.assertEqual(e.call('/api/jobs',job)[0],200)
        def recommended(matches):return {x['id'] for m in matches for x in m['recommended_courses']}
        self.assertIn(cid,recommended(c.ws()['matches']));self.assertIn(cid,recommended(c.call('/api/matches')[1]))
        self.assertEqual(c.call('/api/book',{'course_id':cid,'consent':True})[0],200)
        self.assertEqual(learner.call('/api/book',{'course_id':cid,'consent':True})[0],200)
        booking=next(b for b in c.ws()['bookings'] if b['course_id']==cid)
        booking2=next(b for b in learner.ws()['bookings'] if b['course_id']==cid)
        for b in (booking,booking2):self.assertEqual(v.call(f"/api/bookings/{b['id']}/status",{'status':'Confirmed'})[0],200)
        changed={**payload,'title':'Updated training','description':'## Updated\n\n**Practice**','full_fee_sgd':1250,'seats_total':4,'next_intake':'2028-02-29','provider':'Forged','owner_id':other.ws()['user']['id'],'status':'closed','seats_filled':0}
        for actor in (other,c,e,a):
            self.assertEqual(actor.call(path+'/edit',changed)[0],403)
            self.assertEqual(actor.call(path+'/status',{'status':'closed'})[0],403)
        self.assertEqual(Client(self.url).call(path+'/status',{'status':'closed'})[0],401)
        self.assertEqual(v.call(path+'/edit',{**changed,'seats_total':1})[0],409)
        self.assertEqual(v.call(path+'/edit',{**changed,'description':'x'*3001})[0],400)
        self.assertEqual(v.call(path+'/status',{'status':'invalid'})[0],400)
        self.assertEqual(v.call(path+'/edit',changed)[0],200)
        updated=next(x for x in v.ws()['courses'] if x['id']==cid)
        self.assertEqual(updated['description'],changed['description']);self.assertEqual(updated['title'],changed['title'])
        self.assertEqual(updated['seats_total'],4);self.assertEqual(updated['seats_filled'],2);self.assertEqual(updated['next_intake'],'2028-02-29')
        self.assertEqual(updated['status'],'active');self.assertEqual(updated['owner_id'],co['owner_id']);self.assertEqual(updated['provider'],co['provider'])
        self.assertEqual(v.call(path+'/status',{'status':'closed'})[0],200)
        self.assertNotIn(cid,[x['id'] for x in c.ws()['courses']]);self.assertNotIn(cid,recommended(c.ws()['matches']));self.assertNotIn(cid,recommended(c.call('/api/matches')[1]))
        self.assertEqual(c.call('/api/book',{'course_id':cid,'consent':True}),(409,{'error':'This course is closed'}))
        preserved=next(b for b in c.ws()['bookings'] if b['course_id']==cid)
        for key in ('id','course_id','estimated_fee','created_at'):self.assertEqual(preserved[key],booking[key])
        self.assertEqual(preserved['status'],'Confirmed')
        self.assertEqual(v.call(f"/api/bookings/{booking2['id']}/status",{'status':'Waitlisted'})[0],200)
        self.assertEqual(v.call(path+'/edit',{**changed,'description':'Closed update'})[0],200)
        self.assertEqual(next(x for x in v.ws()['courses'] if x['id']==cid)['status'],'closed')
        self.assertEqual(v.call(path+'/status',{'status':'active'})[0],200)
        self.assertIn(cid,[x['id'] for x in c.ws()['courses']]);self.assertIn(cid,recommended(c.call('/api/matches')[1]))
        self.assertEqual(v.call(f"/api/bookings/{booking2['id']}/status",{'status':'Confirmed'})[0],200)
        self.assertTrue(a.call('/api/audit')[1]['chain_verified'])
        legacy=next(x for x in v.ws()['courses'] if 'status' not in x)
        self.assertIn(legacy['id'],[x['id'] for x in c.ws()['courses']])
        legacy_payload={**payload,'title':legacy['title'],'skills':', '.join(legacy['skills_covered']),'seats_total':legacy['seats_total'],'next_intake':''}
        self.assertEqual(v.call(f"/api/courses/{legacy['id']}/edit",legacy_payload)[0],200)
        self.assertEqual(next(x for x in v.ws()['courses'] if x['id']==legacy['id'])['next_intake'],legacy['next_intake'])
        self.assertEqual(v.call(f"/api/courses/{legacy['id']}/status",{'status':'closed'})[0],200)
        self.assertEqual(v.call(f"/api/courses/{legacy['id']}/status",{'status':'active'})[0],200)

    def test_05_rfq(self):
        e=self.clients['employer'];v=self.clients['vendor'];self.assertEqual(e.call('/api/rfqs',{'title':'Cloud training','category':'Training','units':12,'budget':12000})[0],200);r=e.ws()['rfqs'][0];self.assertEqual(v.call(f'/api/rfqs/{r["id"]}/quote',{'amount':10000,'notes':'Test quote'})[0],200);self.assertEqual(e.ws()['quotes'][0]['amount'],10000);self.assertEqual(self.other.ws()['quotes'],[]);self.assertEqual(self.clients['candidate'].call(f'/api/rfqs/{r["id"]}/quote',{'amount':10})[0],403)
    def test_05a_job_edit_and_close(self):
        e,c=self.clients['employer'],self.clients['candidate']
        job=next(j for j in e.ws()['jobs'] if j['title']=='Test Terraform Engineer')
        jid=job['id'];path=f'/api/jobs/{jid}'
        existing=next(a for a in c.ws()['applications'] if a['job_id']==jid)
        payload={'title':'Updated Terraform Engineer','sector':'IT','district':'Central',
                 'work_mode':'Remote','salary_min_sgd':4000,'salary_max_sgd':6000,
                 'summary':'## Responsibilities\n\n- Terraform','skills':'Terraform, Docker',
                 'owner_id':self.other.ws()['user']['id'],'status':'closed','company':'Untrusted'}
        for client in (self.other,c,self.clients['vendor']):
            self.assertEqual(client.call(path+'/edit',payload)[0],403)
            self.assertEqual(client.call(path+'/status',{'status':'closed'})[0],403)
        self.assertEqual(Client(self.url).call(path+'/edit',payload)[0],401)
        self.assertEqual(e.call(path+'/edit',{**payload,'salary_max_sgd':1})[0],400)
        self.assertEqual(e.call(path+'/status',{'status':'invalid'})[0],400)
        self.assertEqual(e.call(path+'/edit',payload)[0],200)
        updated=next(j for j in e.ws()['jobs'] if j['id']==jid)
        self.assertEqual(updated['title'],payload['title']);self.assertEqual(updated['summary'],payload['summary'])
        self.assertEqual(updated['owner_id'],job['owner_id']);self.assertEqual(updated['company'],job['company'])
        self.assertEqual(updated['status'],'active');self.assertEqual(updated['required_skills'][0],job['required_skills'][0])
        self.assertEqual(e.call(path+'/status',{'status':'closed'})[0],200)
        self.assertNotIn(jid,[m['job']['id'] for m in c.ws()['matches']])
        self.assertNotIn(jid,[m['job']['id'] for m in c.call('/api/matches')[1]])
        self.assertEqual(c.call('/api/apply',{'job_id':jid,'consent':True}),(409,{'error':'This job is closed'}))
        preserved=next(a for a in c.ws()['applications'] if a['job_id']==jid)
        for key in ('id','job_id','status','match_score','created_at'):self.assertEqual(preserved[key],existing[key])
        detail=preserved['job_details']
        self.assertEqual(detail['title'],payload['title']);self.assertEqual(detail['summary'],payload['summary'])
        self.assertEqual(detail['status'],'closed');self.assertEqual(detail['required_skills'],['Terraform','Docker'])
        self.assertEqual(set(detail),{'title','company','sector','district','work_mode','salary_min_sgd','salary_max_sgd','summary','status','required_skills'})
        self.assertEqual(preserved['company_profile']['org_name'],updated['company'])
        self.assertEqual(e.call(path+'/status',{'status':'active'})[0],200)
        self.assertIn(jid,[m['job']['id'] for m in c.ws()['matches']])
        self.assertEqual(c.call('/api/apply',{'job_id':jid,'consent':True})[0],409)

    def test_05b_admin_edit_and_organisation_sync(self):
        a,e,v,c=(self.clients[r] for r in ('admin','employer','vendor','candidate'))
        other=self.other.ws()['user'];path=f"/api/admin/users/{other['id']}/profile"
        payload={'full_name':'Other Updated','email':'other.updated@example.test','org_name':'Other Updated Co','current_password':PW,'role':'admin','status':'disabled'}
        self.assertEqual(e.call(path,payload)[0],403)
        self.assertEqual(a.call(f"/api/admin/users/{a.ws()['user']['id']}/profile",payload)[0],403)
        self.assertEqual(a.call(path,{**payload,'current_password':'wrong'})[0],403)
        self.assertEqual(a.call(path,{**payload,'email':e.ws()['user']['email'].upper()})[0],409)
        self.assertEqual(a.call(path,payload)[0],200)
        self.assertFalse(self.other.ws()['authenticated'])
        edited=next(u for u in a.ws()['users'] if u['id']==other['id'])
        self.assertEqual(edited['role'],'employer');self.assertEqual(edited['status'],'active');self.assertEqual(edited['email'],payload['email'])
        for client,field,items,new_org in [(e,'company','jobs','Updated Employer Co'),(v,'provider','courses','Updated Training Co')]:
            before=client.ws();ids={x['id'] for x in before[items]}
            self.assertEqual(client.call('/api/account/profile',{'org_name':new_org,'current_password':PW})[0],200)
            after=client.ws();self.assertEqual(after['user']['org_name'],new_org)
            self.assertEqual({x['id'] for x in after[items]},ids)
            self.assertTrue(all(x[field]==new_org for x in after[items]))
        self.assertTrue(all(x['company']=='Updated Employer Co' for x in c.ws()['applications']))
        self.assertTrue(all(x['provider']=='Updated Training Co' for x in c.ws()['courses']))

    def test_05c_self_profile_password_session_revocation(self):
        import copy
        def replay(client):
            old=Client(self.url)
            jar=next(h.cookiejar for h in client.opener.handlers if isinstance(h,urllib.request.HTTPCookieProcessor))
            dest=next(h.cookiejar for h in old.opener.handlers if isinstance(h,urllib.request.HTTPCookieProcessor))
            for cookie in jar:dest.set_cookie(copy.copy(cookie))
            return old
        for role,client in self.clients.items():
            with self.subTest(role=role):
                # Isolate rate windows between role subtests.
                with app.RATE_LOCK:app.RATE.clear();app.ACCOUNT_RATE.clear()
                original=client.ws()['user'];email=f'{role}.updated@example.test';new_pw=PW+'-New'
                self.assertEqual(client.call('/api/account/profile',{'full_name':'No change','current_password':'wrong'})[0],403)
                self.assertEqual(client.call('/api/account/profile',{'email':'invalid','current_password':PW})[0],400)
                old=replay(client)
                self.assertEqual(client.call('/api/account/profile',{'full_name':'Updated '+role,'email':email.upper(),'role':'admin','status':'disabled','current_password':PW})[0],200)
                self.assertFalse(old.ws()['authenticated']);self.assertFalse(client.ws()['authenticated'])
                self.assertEqual(client.call('/api/auth/login',{'email':original['email'],'password':PW})[0],401)
                self.assertEqual(client.call('/api/auth/login',{'email':email,'password':PW})[0],200)
                user=client.ws()['user'];self.assertEqual(user['id'],original['id']);self.assertEqual(user['role'],role);self.assertEqual(user['status'],'active');self.assertEqual(user['full_name'],'Updated '+role)
                self.assertEqual(client.call('/api/account/password',{'current_password':PW,'new_password':'short','confirm_password':'short'})[0],400)
                self.assertEqual(client.call('/api/account/password',{'current_password':PW,'new_password':new_pw,'confirm_password':'different'})[0],400)
                old=replay(client)
                self.assertEqual(client.call('/api/account/password',{'current_password':PW,'new_password':new_pw,'confirm_password':new_pw})[0],200)
                self.assertFalse(old.ws()['authenticated']);self.assertFalse(client.ws()['authenticated'])
                self.assertEqual(client.call('/api/auth/login',{'email':email,'password':PW})[0],401)
                self.assertEqual(client.call('/api/auth/login',{'email':email,'password':new_pw})[0],200)
        with app.RATE_LOCK:app.RATE.clear();app.ACCOUNT_RATE.clear()
        c=self.clients['candidate']
        for _ in range(6):self.assertEqual(c.call('/api/account/password',{'current_password':'wrong'})[0],403)
        self.assertEqual(c.call('/api/account/password',{'current_password':'wrong'})[0],429)
        with app.RATE_LOCK:app.ACCOUNT_RATE.clear()
        report=self.clients['admin'].call('/api/audit')[1];self.assertTrue(report['chain_verified'])
        self.assertNotIn(PW,json.dumps(report));self.assertNotIn('password_hash',json.dumps(report))

    def test_05d_related_profiles(self):
        c,e,v,a=(self.clients[r] for r in ('candidate','employer','vendor','admin'))
        email=c.ws()['user']['email']
        def profiles(client,key):
            return [r['person_profile'] for r in client.ws()[key] if r['email']==email]
        for client,key in ((e,'applications'),(v,'bookings')):
            ps=profiles(client,key);self.assertTrue(ps)
            for person in ps:self.assertEqual(set(person),{'full_name','email','professional_shared'});self.assertFalse(person['professional_shared'])
        self.assertEqual(c.call('/api/profile',{'share_related_profile':True,'headline':'Cloud learner <b>','skills':'Python, Azure','age':44,'residency':'SC','skillsfuture_credit_sgd':1234})[0],200)
        for client,key in ((e,'applications'),(v,'bookings')):
            ps=profiles(client,key);self.assertTrue(ps)
            for person in ps:
                self.assertEqual(set(person),{'full_name','email','professional_shared','headline','district','preferred_work_mode','skills'})
                self.assertTrue(person['professional_shared']);self.assertEqual(person['headline'],'Cloud learner <b>')
                self.assertEqual({x['name'] for x in person['skills']},{'Python','Azure'})
            self.assertNotIn('candidate_profile',json.dumps(client.ws()[key]))
            self.assertNotIn('password_hash',json.dumps(client.ws()[key]))
        with app.RATE_LOCK:app.RATE.clear()
        other=Client(self.url);self.assertEqual(other.call('/api/auth/login',{'email':'course-other-vendor@example.test','password':PW})[0],200)
        self.assertEqual(other.ws()['bookings'],[])
        self.assertEqual(self.other.call('/api/auth/login',{'email':'other.updated@example.test','password':PW})[0],200)
        self.assertEqual(self.other.ws()['applications'],[])
        self.assertNotIn('person_profile',json.dumps(self.other.ws()))
        self.assertNotIn('person_profile',json.dumps(a.ws()))
        self.assertNotIn('person_profile',json.dumps(c.ws()))
        self.assertEqual(c.call('/api/profile',{'share_related_profile':False})[0],200)
        for client,key in ((e,'applications'),(v,'bookings')):
            for person in profiles(client,key):self.assertFalse(person['professional_shared']);self.assertNotIn('skills',person)

    def test_05e_rfq_description(self):
        e,v,c,a=(self.clients[r] for r in ('employer','vendor','candidate','admin'))
        desc='## Requirements\n\n- **Azure**\n- <script>unsafe</script>'
        payload={'title':'Markdown RFQ','category':'Cloud training','units':5,'budget':3000,'description':desc}
        for actor in (v,c,a):self.assertEqual(actor.call('/api/rfqs',payload)[0],403)
        for invalid in ('x'*3001,[],None):self.assertEqual(e.call('/api/rfqs',{**payload,'description':invalid})[0],400)
        self.assertEqual(e.call('/api/rfqs',payload)[0],200)
        request=next(r for r in e.ws()['rfqs'] if r['title']==payload['title'])
        self.assertEqual(request['description'],desc)
        self.assertEqual(next(r for r in v.ws()['rfqs'] if r['id']==request['id'])['description'],desc)
        self.assertNotIn('rfqs',c.ws());self.assertNotIn(request['id'],[r['id'] for r in self.other.ws()['rfqs']])
        self.assertEqual(v.call(f"/api/rfqs/{request['id']}/quote",{'amount':2500,'notes':'Test'})[0],200)
        db.init_db(self.path)
        self.assertEqual(next(r for r in e.ws()['rfqs'] if r['id']==request['id'])['description'],desc)
        self.assertEqual(next(r for r in e.ws()['rfqs'] if r['title']=='Cloud training')['description'],'')
        self.assertTrue(any(q['rfq_id']==request['id'] for q in e.ws()['quotes']))

    def test_05f_about_me_and_supplier_profiles(self):
        c,e,v,a=(self.clients[r] for r in ('candidate','employer','vendor','admin'))
        intro={r:f'## {r} introduction\n\n**Cloud** <script>not markup</script>' for r in ('candidate','employer','vendor')}
        with app.RATE_LOCK:app.RATE.clear()
        other_vendor=Client(self.url)
        self.assertEqual(other_vendor.call('/api/auth/login',{'email':'course-other-vendor@example.test','password':PW})[0],200)
        uid={r:client.ws()['user']['id'] for r,client in [('candidate',c),('employer',e),('vendor',v)]}
        def applicant_profiles():return [x['person_profile'] for x in e.ws()['applications'] if x['email']==c.ws()['user']['email']]
        def learner_profiles():return [x['person_profile'] for x in v.ws()['bookings'] if x['user_id']==uid['candidate']]
        def supplier_profiles():return [q['supplier_profile'] for q in e.ws()['quotes'] if q['vendor_id']==uid['vendor']]
        def employer_profiles():return [x['business_profile'] for x in v.ws()['rfqs'] if x['owner_id']==uid['employer']]
        def job_profiles():return [m['job']['business_profile'] for m in c.ws()['matches'] if m['job']['owner_id']==uid['employer']]
        def activity_profiles():return [x['company_profile'] for x in c.ws()['applications'] if x['company']==e.ws()['user']['org_name']]
        def course_profiles():return [co['business_profile'] for co in c.ws()['courses'] if co['owner_id']==uid['vendor']]
        groups=[('candidate',applicant_profiles),('candidate',learner_profiles),('vendor',supplier_profiles),('employer',employer_profiles),('employer',job_profiles),('vendor',course_profiles),('employer',activity_profiles)]
        for r,client in [('candidate',c),('employer',e),('vendor',v)]:
            for invalid in (None,[],123,'x'*3001):
                self.assertEqual(client.call('/api/profile',{'about_me':invalid})[0],400)
            self.assertEqual(client.call('/api/profile',{'share_about_me':'true'})[0],400)
            self.assertEqual(client.call('/api/profile',{'about_me':intro[r]})[0],200)
            self.assertEqual(client.ws()['user']['about_me'],intro[r])
        for _,get in groups:
            self.assertTrue(get());self.assertTrue(all('about_me' not in p for p in get()))
        for r,client in [('candidate',c),('employer',e),('vendor',v)]:
            self.assertEqual(client.call('/api/profile',{'share_about_me':True,'user_id':uid['candidate'],'role':'admin'})[0],200)
            self.assertEqual(client.ws()['user']['role'],r)
        for r,get in groups:
            for p in get():
                self.assertEqual(p['about_me'],intro[r]);self.assertNotIn('profile',p);self.assertNotIn('password_hash',p)
                if r!='candidate':self.assertEqual(set(p),{'org_name','about_me'})
                else:self.assertNotIn('skills',p) # independent of professional-profile consent
        self.assertEqual(self.other.ws()['quotes'],[])
        self.assertEqual(self.other.ws()['applications'],[])
        self.assertEqual(other_vendor.ws()['bookings'],[])
        self.assertNotIn(intro['candidate'],json.dumps(e.ws()['candidates']))
        # Admin may see explicitly shared About me in the professional profile,
        # but not private fields or raw profile JSON.
        for r in uid:
            record=next(x for x in a.ws()['users'] if x['id']==uid[r])
            self.assertEqual(record['professional_profile']['about_me'],intro[r])
            self.assertNotIn('profile',record);self.assertNotIn('password_hash',record)
            expected={'headline','district','about_me'} | ({'skills','preferred_work_mode'} if r=='candidate' else set())
            self.assertEqual(set(record['professional_profile']),expected)
        self.assertEqual(a.call('/api/profile',{'about_me':'admin'})[0],403)
        self.assertEqual(Client(self.url).call('/api/profile',{'about_me':'anonymous'})[0],401)
        matches=c.call('/api/matches')[1]
        self.assertTrue(any(m['job'].get('business_profile',{}).get('about_me')==intro['employer'] for m in matches))
        self.assertTrue(any(co.get('business_profile',{}).get('about_me')==intro['vendor'] for m in matches for co in m['recommended_courses']))
        # Disabled suppliers retain historical quotes but no longer share introductions.
        self.assertEqual(a.call(f"/api/admin/users/{uid['vendor']}/status",{'status':'disabled'})[0],200)
        self.assertTrue(supplier_profiles());self.assertTrue(all('about_me' not in p for p in supplier_profiles()))
        self.assertEqual(a.call(f"/api/admin/users/{uid['vendor']}/status",{'status':'active'})[0],200)
        self.assertEqual(v.call('/api/auth/login',{'email':'vendor.updated@example.test','password':PW+'-New'})[0],200)
        # Withdrawal and clearing take effect on the next request, including existing records.
        self.assertEqual(v.call('/api/profile',{'about_me':''})[0],200)
        self.assertEqual(c.call('/api/profile',{'share_about_me':False})[0],200)
        self.assertEqual(e.call('/api/profile',{'share_about_me':False})[0],200)
        for _,get in groups:
            self.assertTrue(all('about_me' not in p for p in get()))
        self.assertEqual(c.ws()['user']['about_me'],intro['candidate'])
        self.assertTrue(a.call('/api/audit')[1]['chain_verified'])
        self.assertNotIn(intro['candidate'],json.dumps(a.call('/api/audit')[1]))

    def test_05g_admin_professional_profiles(self):
        a,c,e,v=(self.clients[r] for r in ('admin','candidate','employer','vendor'))
        def record(uid):return next(x for x in a.ws()['users'] if x['id']==uid)
        uid=c.ws()['user']['id']
        p=record(uid)['professional_profile']
        self.assertEqual(p['headline'],c.ws()['user']['headline'])
        self.assertEqual(p['district'],c.ws()['user']['district'])
        self.assertEqual([s['name'] for s in p['skills']],[s['name'] for s in c.ws()['user']['skills']])
        self.assertNotIn('about_me',p) # withdrawn in prior test
        self.assertNotIn('professional_profile',record(a.ws()['user']['id']))
        for client in (c,e,v):
            self.assertNotIn('users',client.ws())
            self.assertNotIn('professional_profile',json.dumps(client.ws()))
        # Pending or disabled users retain identity but no professional profile.
        other=self.other.ws()['user']['id']
        try:
            for status in ('pending','disabled'):
                self.assertEqual(a.call(f'/api/admin/users/{other}/status',{'status':status})[0],200)
                self.assertNotIn('professional_profile',record(other))
        finally:
            self.assertEqual(a.call(f'/api/admin/users/{other}/status',{'status':'active'})[0],200)
        self.assertIn('professional_profile',record(other))

    def test_05h_talent_invitation_workflow(self):
        e,c,v=(self.clients[r] for r in ('employer','candidate','vendor'))
        other=self.other
        with app.RATE_LOCK:app.RATE.clear()
        self.assertEqual(other.call('/api/auth/login',{'email':'other.updated@example.test','password':PW})[0],200)
        learner=Client(self.url)
        self.assertEqual(learner.call('/api/auth/login',{'email':'course-other-candidate@example.test','password':PW})[0],200)
        uid=c.ws()['user']['id']
        self.assertEqual(c.call('/api/profile',{'discoverable':True,'skills':'Python, Azure','headline':'Cloud talent','target_salary_sgd':8000})[0],200)
        payload={'title':'Talent pool test','sector':'IT','district':'Central','work_mode':'Hybrid','salary_min_sgd':3000,'salary_max_sgd':5000,'summary':'## Job details','skills':'Python, Azure'}
        jobs=[]
        for n in range(4):
            self.assertEqual(e.call('/api/jobs',{**payload,'title':f'Talent test {n}'})[0],200)
            jobs.append(e.ws()['jobs'][0]['id'])
        def talent(client):return next(t for t in client.ws()['candidates'] if t['headline']=='Cloud talent')
        profile=talent(e);key=profile['talent_key'];alias=profile['alias']
        self.assertNotEqual(key,talent(other)['talent_key'])
        self.assertNotIn(uid,json.dumps(profile));self.assertNotIn(c.ws()['user']['email'],json.dumps(profile))
        self.assertEqual(set(profile),{'talent_key','alias','headline','skills','district','preferred_work_mode','job_matches'})
        score=profile['job_matches'][str(jobs[0])]['score'];self.assertGreater(score,0)
        self.assertEqual(c.call('/api/profile',{'target_salary_sgd':1000})[0],200)
        self.assertEqual(talent(e)['job_matches'][str(jobs[0])]['score'],score)
        path='/api/talent/invite';request=lambda j:{'job_id':j,'talent_key':key}
        self.assertEqual(v.call(path,request(jobs[0]))[0],403)
        self.assertEqual(other.call(path,request(jobs[0]))[0],403)
        self.assertEqual(other.call('/api/jobs',{**payload,'title':'Other talent job'})[0],200)
        self.assertEqual(other.call(path,request(other.ws()['jobs'][0]['id']))[0],404)
        self.assertEqual(e.call(path,request(jobs[0]))[0],200)
        self.assertEqual(e.call(path,request(jobs[0]))[0],409)
        inv=c.ws()['invitations'][0];iid=inv['id'];accept=f'/api/talent/invitations/{iid}/apply'
        self.assertEqual(inv['job_details']['summary'],'## Job details')
        self.assertEqual(e.ws()['invitations'][0]['alias'],alias)
        self.assertNotIn(uid,json.dumps(e.ws()['invitations']))
        self.assertEqual(other.ws()['invitations'],[]);self.assertNotIn('invitations',v.ws())
        self.assertTrue(any(n['title']=='Invitation to apply' for n in c.ws()['notifications']))
        self.assertEqual(learner.call(accept,{'consent':True})[0],404)
        self.assertEqual(e.call(accept,{'consent':True})[0],403)
        self.assertEqual(c.call(accept,{})[0],400)
        self.assertEqual(e.call(f'/api/jobs/{jobs[0]}/status',{'status':'closed'})[0],200)
        self.assertEqual(c.ws()['invitations'][0]['status'],'Unavailable')
        self.assertEqual(c.call(accept,{'consent':True})[0],409)
        self.assertEqual(e.call(f'/api/jobs/{jobs[0]}/status',{'status':'active'})[0],200)
        self.assertEqual(c.call(accept,{'consent':True})[0],200)
        self.assertEqual(c.call(accept,{'consent':True})[0],409)
        self.assertEqual(e.ws()['invitations'][0]['status'],'Applied')
        self.assertTrue(any(a['job_id']==jobs[0] for a in c.ws()['applications']))
        self.assertEqual(e.call(path,request(jobs[1]))[0],200)
        iid=c.ws()['invitations'][0]['id']
        self.assertEqual(c.call(f'/api/talent/invitations/{iid}/decline',{})[0],200)
        self.assertEqual(e.ws()['invitations'][0]['status'],'Declined')
        self.assertFalse(any(a['job_id']==jobs[1] for a in c.ws()['applications']))
        self.assertEqual(e.call(path,request(jobs[2]))[0],200)
        self.assertEqual(c.call('/api/apply',{'job_id':jobs[2],'consent':True})[0],200)
        self.assertEqual(e.ws()['invitations'][0]['status'],'Applied')
        self.assertEqual(e.call(path,request(jobs[3]))[0],200)
        self.assertEqual(c.call('/api/profile',{'discoverable':False})[0],200)
        self.assertEqual(c.ws()['invitations'][0]['status'],'Cancelled')
        self.assertEqual(e.ws()['invitations'][0]['status'],'Cancelled')
        self.assertFalse(any(t['talent_key']==key for t in e.ws()['candidates']))
        self.assertEqual(e.call(path,request(jobs[3]))[0],404)
        self.assertEqual(c.call(f"/api/talent/invitations/{c.ws()['invitations'][0]['id']}/apply",{'consent':True})[0],409)
        # Persisted daily cap: populate the remaining 16 invitations, then reject a fresh one.
        self.assertEqual(c.call('/api/profile',{'discoverable':True})[0],200)
        owner=e.ws()['user']['id']
        with db.connect(self.path,write=True) as conn:
            listing=json.loads(conn.execute('SELECT data FROM jobs WHERE id=?',(jobs[0],)).fetchone()['data'])
            for _ in range(16):
                jid=conn.execute('INSERT INTO jobs(owner_id,data) VALUES(?,?) RETURNING id',(owner,json.dumps(listing))).fetchone()['id']
                conn.execute('INSERT INTO talent_invitations(job_id,candidate_id,created_at) VALUES(?,?,?)',(jid,uid,db.now()))
        self.assertEqual(e.call('/api/jobs',{**payload,'title':'Rate limit test'})[0],200)
        self.assertEqual(e.call(path,request(e.ws()['jobs'][0]['id']))[0],429)
        self.assertEqual(c.call('/api/profile',{'discoverable':False})[0],200)
        self.assertTrue(self.clients['admin'].call('/api/audit')[1]['chain_verified'])

    def test_06_session_and_audit(self):
        a=self.clients['admin'];c=self.clients['candidate'];self.assertTrue(a.call('/api/audit')[1]['chain_verified']);self.assertEqual(c.call('/api/notifications/read',{})[0],200);self.assertTrue(all(n['is_read'] for n in c.ws()['notifications']));self.assertEqual(c.call('/api/auth/logout',{})[0],200);self.assertFalse(c.ws()['authenticated']);self.assertEqual(c.call('/api/events')[0],401)
        with db.connect(self.path) as conn:
            self.assertFalse(any(r['password_hash']==PW for r in conn.execute('SELECT password_hash FROM users')));self.assertTrue(all(len(r['token_hash'])==64 for r in conn.execute('SELECT token_hash FROM sessions')))
if __name__=='__main__':unittest.main()
