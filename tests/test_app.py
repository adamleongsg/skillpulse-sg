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
        self.assertEqual(health['version'], '3.1')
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
        v=self.clients['vendor'];c=self.clients['candidate'];self.assertEqual(v.call('/api/courses',{'title':'Test Terraform Course','skills':'Terraform','duration':'2 days','next_intake':'Next month','full_fee_sgd':1000,'seats_total':1,'levelup_eligible':True})[0],200);co=v.ws()['courses'][0];self.assertEqual(c.call('/api/book',{'course_id':co['id'],'consent':True})[0],200);b=v.ws()['bookings'][0];self.assertEqual(self.clients['employer'].call(f'/api/bookings/{b["id"]}/status',{'status':'Confirmed'})[0],403);self.assertEqual(v.call(f'/api/bookings/{b["id"]}/status',{'status':'Confirmed'})[0],200);self.assertEqual(v.ws()['courses'][0]['seats_filled'],1);self.assertEqual(v.call(f'/api/bookings/{b["id"]}/status',{'status':'Confirmed'})[0],200);self.assertEqual(v.ws()['courses'][0]['seats_filled'],1);self.assertEqual(v.call(f'/api/bookings/{b["id"]}/status',{'status':'Waitlisted'})[0],200);self.assertEqual(v.ws()['courses'][0]['seats_filled'],0)
    def test_05_rfq(self):
        e=self.clients['employer'];v=self.clients['vendor'];self.assertEqual(e.call('/api/rfqs',{'title':'Cloud training','category':'Training','units':12,'budget':12000})[0],200);r=e.ws()['rfqs'][0];self.assertEqual(v.call(f'/api/rfqs/{r["id"]}/quote',{'amount':10000,'notes':'Test quote'})[0],200);self.assertEqual(e.ws()['quotes'][0]['amount'],10000);self.assertEqual(self.other.ws()['quotes'],[]);self.assertEqual(self.clients['candidate'].call(f'/api/rfqs/{r["id"]}/quote',{'amount':10})[0],403)
    def test_06_session_and_audit(self):
        a=self.clients['admin'];c=self.clients['candidate'];self.assertTrue(a.call('/api/audit')[1]['chain_verified']);self.assertEqual(c.call('/api/notifications/read',{})[0],200);self.assertTrue(all(n['is_read'] for n in c.ws()['notifications']));self.assertEqual(c.call('/api/auth/logout',{})[0],200);self.assertFalse(c.ws()['authenticated']);self.assertEqual(c.call('/api/events')[0],401)
        with db.connect(self.path) as conn:
            self.assertFalse(any(r['password_hash']==PW for r in conn.execute('SELECT password_hash FROM users')));self.assertTrue(all(len(r['token_hash'])==64 for r in conn.execute('SELECT token_hash FROM sessions')))
if __name__=='__main__':unittest.main()
