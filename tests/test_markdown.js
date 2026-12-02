'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

// Run the real frontend script with inert DOM/network stubs, not a duplicate parser.
const listeners = {};
const root = {addEventListener(type,fn) {(listeners[type]??=[]).push(fn);}};
const context = vm.createContext({
    document: {querySelector: () => root, documentElement: {dataset: {}}},
    localStorage: {getItem: () => null},
    fetch: () => new Promise(() => {}),
});
vm.runInContext(fs.readFileSync(path.join(__dirname, '../static/app.js'), 'utf8'), context);
const render = value => context.renderMarkdown(value);

test('headings, paragraphs, newlines and inline formatting', () => {
    assert.equal(render('## Summary\r\n\r\n**Python** and *Linux*\r\n`Docker`'),
        '<h5>Summary</h5><p><strong>Python</strong> and <em>Linux</em><br><code>Docker</code></p>');
});
test('unordered and ordered lists, separators, plain bullets', () => {
    assert.equal(render('- Azure\n• Docker\n\n3. Terraform\n4. Git\n\n---'),
        '<ul><li>Azure</li><li>Docker</li></ul><ol start="3"><li>Terraform</li><li>Git</li></ol><hr>');
});
test('plain descriptions and empty values remain readable', () => {
    assert.equal(render('A normal job & career.\nAnother line'), '<p>A normal job &amp; career.<br>Another line</p>');
    assert.equal(render(null), '');
    assert.equal(render(' \n '), '');
});
test('raw HTML and dangerous links are never active markup', () => {
    const result = render('## <img src=x onerror=alert(1)>\n- **<script>alert(1)</script>**\n`<iframe>`\n[click](javascript:alert(1))\n&lt;svg onload=alert(1)&gt;');
    assert.ok(!/<(?:img|script|iframe|a|svg)\b/i.test(result));
    assert.ok(result.includes('&lt;img src=x onerror=alert(1)&gt;'));
    assert.ok(result.includes('<strong>&lt;script&gt;alert(1)&lt;/script&gt;</strong>'));
    assert.ok(result.includes('<code>&lt;iframe&gt;</code>'));
    assert.ok(result.includes('[click](javascript:alert(1))'));
    assert.ok(result.includes('&amp;lt;svg'));
});
test('editor keeps original summary field and non-submitting buttons', () => {
    const html = context.markdownEditor();
    assert.match(html, /<textarea[^>]*name="summary"[^>]*maxlength="3000"[^>]*required/);
    assert.equal((html.match(/<button type="button"/g)||[]).length, 9);
    assert.match(html, /data-md-action="preview"/);
});
test('toolbar wraps selected text and enforces max length', () => {
    const field = {value:'Python',selectionStart:0,selectionEnd:6,maxLength:3000,form:{dataset:{}},
        setRangeText(s,a,b){this.value=this.value.slice(0,a)+s+this.value.slice(b);},focus(){},setSelectionRange(a,b){this.selectionStart=a;this.selectionEnd=b;},dispatchEvent(){this.changed=true;}};
    context.Event=class {constructor(type){this.type=type;}};
    const editor={querySelector:()=>field};
    context.editMarkdown(editor,'bold');
    assert.equal(field.value,'**Python**');assert.equal(field.selectionStart,2);assert.equal(field.selectionEnd,8);assert.ok(field.changed);
    context.message=()=>{};field.maxLength=10;context.editMarkdown(editor,'code');assert.equal(field.value,'**Python**');
});

test('published job editor pre-fills and escapes Markdown content', () => {
    const html=context.markdownEditor('</textarea><script>alert(1)</script>');
    assert.ok(html.includes('&lt;/textarea&gt;&lt;script&gt;alert(1)&lt;/script&gt;'));
    assert.equal((html.match(/<textarea/g)||[]).length,1);
});
test('identity form escapes attributes and only business roles see organisation', () => {
    const u={full_name:'" onfocus="evil()',email:'a@example.test',org_name:'A & B',role:'employer'};
    const html=context.identityFields(u);
    assert.ok(html.includes('&quot; onfocus=&quot;evil()'));
    assert.ok(html.includes('name="org_name"'));
    assert.ok(!context.identityFields({...u,role:'candidate'}).includes('name="org_name"'));
    assert.ok(!html.includes('name="role"'));
});

test('employer management renders correct edit endpoint and closed-job actions', () => {
    const html=vm.runInContext(`w={jobs:[{id:123,title:'Existing job',company:'Example',sector:'IT',district:'Central',work_mode:'Remote',salary_min_sgd:1000,salary_max_sgd:2000,summary:'## Saved summary',required_skills:[{name:'Python'}],status:'closed'}],applications:[{job_id:123}]};editingJob=123;employerJobs()`,context);
    assert.match(html,/data-path="\/api\/jobs\/123\/edit"/);
    assert.match(html,/value="Existing job"/);
    assert.match(html,/## Saved summary<\/textarea>/);
    assert.match(html,/data-action="reopen-job"/);
    assert.match(html,/1 application\(s\)/);
    assert.doesNotMatch(html,/data-action="close-job"/);
});
test('admin editor protects administrator accounts and renders the selected user form', () => {
    const html=vm.runInContext(`w={users:[{id:'abc',role:'employer',full_name:'Employer',email:'e@example.test',org_name:'Example',status:'active'},{id:'def',role:'admin',full_name:'Admin',email:'a@example.test',org_name:'',status:'active'}]};editingUser='abc';userSearch='';adminUsers()`,context);
    assert.match(html,/data-path="\/api\/admin\/users\/abc\/profile"/);
    assert.match(html,/Your administrator password/);
    assert.match(html,/Protected/);
    assert.doesNotMatch(html,/data-id="def"/);
});

test('course editor shares Markdown controls without changing the job summary field', () => {
    const html=context.markdownEditor('## Course <img src=x>','course');
    assert.match(html,/for="course-description">Course description/);
    assert.match(html,/<textarea[^>]*id="course-description" name="description"[^>]*maxlength="3000"/);
    assert.match(html,/data-md-action="preview"/);
    assert.ok(html.includes('## Course &lt;img src=x&gt;'));
    assert.doesNotMatch(html,/name="summary"/);
    assert.match(context.markdownEditor(),/name="summary"/);
});
test('vendor course edit pre-fills description and preserves confirmed seat minimum', () => {
    const html=vm.runInContext(`w={user:{role:'vendor'},courses:[{id:9,title:'Cloud course',provider:'Academy',duration:'3 days',full_fee_sgd:1200,next_intake:'January',skills_covered:['Azure'],seats_total:8,seats_filled:2,description:'## Overview',status:'closed',levelup_eligible:true}],bookings:[{course_id:9}]};editingCourse=9;vendorCourses()`,context);
    assert.match(html,/data-path="\/api\/courses\/9\/edit"/);
    assert.match(html,/value="Cloud course"/);
    assert.match(html,/name="seats_total"[^>]*value="8" min="2"/);
    assert.match(html,/## Overview<\/textarea>/);
    assert.match(html,/<h5>Overview<\/h5>/);
    assert.match(html,/data-action="reopen-course"/);
    assert.match(html,/data-action="cancel-course-edit"/);
    assert.match(html,/1 booking\(s\)/);
    assert.doesNotMatch(html,/data-action="close-course"/);
});
test('candidate sees safely formatted course descriptions and no management controls', () => {
    const html=vm.runInContext(`w={user:{role:'candidate'},bookings:[]};courseCard({id:9,title:'Cloud',provider:'Academy',duration:'3 days',full_fee_sgd:1000,seats_total:4,seats_filled:1,description:'**Azure** <script>bad</script>'})`,context);
    assert.match(html,/<strong>Azure<\/strong> &lt;script&gt;bad&lt;\/script&gt;/);
    assert.match(html,/data-action="book"/);
    assert.doesNotMatch(html,/data-action="(?:edit|close|reopen)-course"|<script>/);
    assert.equal(vm.runInContext(`courseDescription({})`,context),'');
    assert.doesNotMatch(vm.runInContext(`courseBookingAction({id:9,status:'closed',seats_total:4,seats_filled:1})`,context),/data-action="book"/);
});

test('applicant and learner details use escaped, owner-scoped profile data', () => {
    const record={id:7,full_name:'<img src=x>',email:'a@example.test',person_profile:{full_name:'<img src=x>',email:'a@example.test',professional_shared:true,headline:'<script>x</script>',district:'Central',preferred_work_mode:'Hybrid',skills:[{name:'<svg>',tier:'claimed'}]}};
    const html=context.personProfile(record);
    assert.match(html,/<summary>&lt;img src=x&gt;/);
    assert.match(html,/&lt;script&gt;x&lt;\/script&gt;/);
    assert.match(html,/&lt;svg&gt; · claimed/);
    assert.doesNotMatch(html,/<(?:script|img|svg)\b/);
    assert.doesNotMatch(context.personProfile({...record,person_profile:{...record.person_profile,professional_shared:false}}),/Headline:|&lt;svg&gt;/);
    context.sampleRecord=record;
    assert.match(vm.runInContext(`page='Applicants';w={user:{role:'employer'},applications:[{...sampleRecord,job_title:'Cloud',match_score:80,status:'Submitted'}]};content()`,context),/person-profile/);
    assert.match(vm.runInContext(`page='Bookings';w={user:{role:'vendor'},bookings:[{...sampleRecord,course_title:'Cloud',estimated_fee:500,status:'Pending'}]};content()`,context),/person-profile/);
});
test('RFQ editor and employer/vendor views render Markdown safely', () => {
    const editor=context.markdownEditor('## Test','rfq');
    assert.match(editor,/id="rfq-description" name="description"/);
    assert.match(editor,/data-md-action="preview"/);
    const request={id:3,title:'Cloud',category:'Training',units:2,budget:500,org_name:'Example',description:'## Requirements\n\n**Azure** <script>x</script>'};
    context.sampleRFQ=request;
    for(const role of ['employer','vendor']){
        context.sampleRole=role;
        const html=vm.runInContext(`page='RFQs & quotes';w={user:{role:sampleRole},rfqs:[sampleRFQ],quotes:[]};content()`,context);
        assert.match(html,/<h5>Requirements<\/h5>/);
        assert.match(html,/<strong>Azure<\/strong> &lt;script&gt;/);
        assert.doesNotMatch(html,/<script>/);
        if(role==='employer')assert.match(html,/data-path="\/api\/rfqs"/);
        else assert.match(html,/data-path="\/api\/rfqs\/3\/quote"/);
    }
    assert.equal(context.rfqDescription({}),'');
});

test('About me editor is optional, role-specific, and has independent sharing controls', () => {
    for(const role of ['candidate','employer','vendor']){
        const html=context.aboutPanel({role,about_me:'## Intro <img src=x>',share_about_me:true});
        assert.match(html,/id="about-me" name="about_me"/);
        assert.match(html,/data-md-action="preview"/);
        assert.match(html,/name="share_about_me" checked/);
        assert.match(html,/## Intro &lt;img src=x&gt;<\/textarea>/);
        assert.doesNotMatch(html,/<textarea[^>]*required|<img\b/);
    }
    assert.equal(context.aboutPanel({role:'admin'}),'');
    assert.doesNotMatch(context.aboutPanel({role:'candidate'}),/name="share_about_me" checked/);
});
test('shared About me and supplier profiles render safely in relevant views', () => {
    const about='## Experience\n\n**Cloud** <script>bad</script>';
    const business={org_name:'Academy <img>',about_me:about};
    const record={full_name:'Learner',email:'learner@example.test',person_profile:{full_name:'Learner',email:'learner@example.test',professional_shared:false,about_me:about}};
    for(const html of [context.personProfile(record),context.businessProfile(business,'View supplier profile')]){
        assert.match(html,/<h5>Experience<\/h5>/);
        assert.match(html,/<strong>Cloud<\/strong> &lt;script&gt;/);
        assert.doesNotMatch(html,/<(?:script|img)\b/);
    }
    context.sampleBusiness=business;
    const employer=vm.runInContext(`page='RFQs & quotes';w={user:{role:'employer'},rfqs:[],quotes:[{title:'Cloud',org_name:'Academy',supplier_profile:sampleBusiness,amount:500,notes:'Quote'}]};content()`,context);
    assert.match(employer,/View supplier profile/);assert.match(employer,/<h5>Experience<\/h5>/);
    const vendor=vm.runInContext(`page='RFQs & quotes';w={user:{role:'vendor'},quotes:[],rfqs:[{id:3,title:'Cloud',org_name:'Company',category:'Training',units:2,budget:500,business_profile:sampleBusiness}]};content()`,context);
    assert.match(vendor,/View employer profile/);assert.match(vendor,/<h5>Experience<\/h5>/);
    const course=vm.runInContext(`w={user:{role:'candidate'},bookings:[]};courseCard({id:9,title:'Cloud',provider:'Academy',duration:'3 days',full_fee_sgd:1000,seats_total:4,seats_filled:1,business_profile:sampleBusiness})`,context);
    assert.match(course,/View provider profile/);assert.match(course,/<h5>Experience<\/h5>/);
    assert.doesNotMatch(context.businessProfile({org_name:'Academy'},'View supplier profile'),/class="profile-about"/);
});

test('activity job and company details show current closed listing without exposing actions or raw HTML', () => {
    context.activityRecord={job_title:'Cloud <img>',company:'Example Co',match_score:85,status:'Shortlisted',job_details:{title:'Cloud <img>',company:'Example Co',sector:'IT',district:'Central',work_mode:'Hybrid',salary_min_sgd:3000,salary_max_sgd:5000,summary:'## Responsibilities\n\n**Azure** <script>bad</script>',status:'closed',required_skills:['Terraform','<svg>']},company_profile:{org_name:'Example Co',about_me:'## Company intro\n\n**Cloud**'}};
    const html=vm.runInContext(`page='My activity';w={user:{role:'candidate'},applications:[activityRecord],bookings:[]};content()`,context);
    assert.match(html,/<summary>Cloud &lt;img&gt;/);
    assert.match(html,/View job details/);assert.match(html,/View company profile/);
    assert.match(html,/Closed/);assert.match(html,/Shortlisted/);assert.match(html,/85%/);
    assert.match(html,/<h5>Responsibilities<\/h5>/);assert.match(html,/<h5>Company intro<\/h5>/);
    assert.match(html,/&lt;script&gt;bad&lt;\/script&gt;/);assert.match(html,/&lt;svg&gt;/);
    assert.doesNotMatch(html,/<(?:script|img|svg)\b|data-action="apply"/);
});
test('intake date picker validates calendar dates and preserves legacy text', () => {
    assert.match(context.intakeField({}),/name="next_intake" type="date" value="" required/);
    assert.match(context.intakeField({next_intake:'2028-02-29'}),/type="date" value="2028-02-29" required/);
    const legacy=context.intakeField({next_intake:'Dec 16 • <img>'});
    assert.match(legacy,/type="date" value=""/);assert.match(legacy,/Dec 16 • &lt;img&gt;/);assert.doesNotMatch(legacy,/required|<img\b/);
    assert.equal(context.isIntakeDate('2027-02-29'),false);
    assert.equal(context.isIntakeDate('2028-02-29'),true);
    assert.equal(context.intakeLabel('Dec 16 • Hybrid'),'Dec 16 • Hybrid');
    assert.match(context.intakeLabel('2028-02-29'),/29 Feb 2028/);
});


test('course cards identify the next intake date for candidates and vendors', () => {
    for(const role of ['candidate','vendor']){
        context.intakeRole=role;
        for(const value of ['2028-02-29','Dec 16 • Hybrid','<img src=x>',undefined]){
            context.intakeValue=value;
            const html=vm.runInContext(`w={user:{role:intakeRole},bookings:[]};courseCard({id:9,title:'Cloud',provider:'Academy',duration:'3 days',full_fee_sgd:1000,seats_total:4,seats_filled:1,next_intake:intakeValue})`,context);
            assert.ok(html.includes('Next intake date: '));
            assert.ok(html.includes(' · 3 seats left'));
            assert.doesNotMatch(html,/<img\b/);
            if(value==='2028-02-29')assert.match(html,/Next intake date: 29 Feb 2028/);
            if(value===undefined)assert.match(html,/Next intake date: Not specified/);
        }
    }
});

test('training search matches titles, providers and skills case-insensitively, including multiple terms', () => {
    const courses=[
        {id:1,title:'Applied AI',provider:'Generation Singapore',skills_covered:['Python','LLM'],next_intake:'2027-02-17'},
        {id:2,title:'Cloud Foundations',provider:'Another Academy',skills_covered:['Azure','Terraform'],next_intake:'2027-01-22'},
        {id:3,title:'Azure Workshop',provider:'Generation Singapore',skills_covered:['Docker'],next_intake:'Dec 16 • Hybrid'},
        {id:4,title:'Networking',provider:'Other',skills_covered:[],next_intake:null},
    ];
    const ids=(query,order)=>Array.from(context.filterTrainingCourses(courses,query,order),c=>c.id);
    assert.deepEqual(ids('  APPLIED   ai '),[1]);
    assert.deepEqual(ids('generation singapore'),[1,3]);
    assert.deepEqual(ids('terraform'),[2]);
    assert.deepEqual(ids('generation python'),[1]);
    assert.deepEqual(ids('azure'),[2,3]);
    assert.deepEqual(ids('quantum cryptography'),[]);
    assert.deepEqual(ids(''),[2,1,3,4]);
    assert.deepEqual(ids('','latest'),[1,2,3,4]);
    assert.deepEqual(courses.map(c=>c.id),[1,2,3,4]);
});
test('training dates sort chronologically across years, retain ties and keep invalid or legacy dates last', () => {
    const courses=['2027-02-29','2028-02-29','2026-12-31','2027-01-01','2027-01-01','Dec 16 • Hybrid',''].map((next_intake,id)=>({id,next_intake}));
    const ids=order=>Array.from(context.filterTrainingCourses(courses,'',order),c=>c.id);
    assert.deepEqual(ids('earliest'),[2,3,4,1,0,5,6]);
    assert.deepEqual(ids('latest'),[1,3,4,2,0,5,6]);
});
test('candidate training search UI retains state and booking/fee rendering; query is escaped', () => {
    context.trainingFixture=[{id:8,title:'Python',provider:'Generation Singapore',duration:'3 days',skills_covered:['Python'],full_fee_sgd:1000,seats_total:4,seats_filled:1,next_intake:'2027-01-22',subsidy:{net_out_of_pocket_sgd:450,ssg_subsidy_pct:50,skillsfuture_used_sgd:50,levelup_used_sgd:0}}];
    try {
        const html=vm.runInContext(`page='Training';w={user:{role:'candidate'},courses:trainingFixture,bookings:[{course_id:8,status:'Confirmed'}]};courseSearch='python';courseSort='latest';content()`,context);
        assert.match(html,/id="course-search" type="search" value="python"/);
        assert.match(html,/id="course-sort"/);
        assert.match(html,/value="latest" selected/);
        assert.match(html,/1 of 1 courses/);
        assert.match(html,/Next intake date: 22 Jan 2027/);
        assert.match(html,/Booked/);
        assert.match(html,/Fee estimate/);
        assert.match(html,/\$450/);
        const empty=vm.runInContext(`courseSearch='<img src=x>';content()`,context);
        assert.match(empty,/&lt;img src=x&gt;/);
        assert.doesNotMatch(empty,/<img\b/);
        assert.match(empty,/0 of 1 courses/);
        assert.match(empty,/No matching courses/);
        assert.match(vm.runInContext(`w.courses=[];content()`,context),/No courses available yet/);
    } finally {vm.runInContext(`courseSearch='';courseSort='earliest'`,context);}
});

test('training input and sort events update results without rebuilding search controls', () => {
    const original=context.document.querySelector;
    const count={},results={};
    context.document.querySelector=selector=>({'#course-count':count,'#course-results':results})[selector];
    try {
        vm.runInContext(`page='Training';w={authenticated:true,user:{role:'candidate'},bookings:[],courses:[{...trainingFixture[0],id:9,title:'Later Python',next_intake:'2027-03-01'}, {...trainingFixture[0],title:'Earlier Python'},{...trainingFixture[0],id:10,title:'Unrelated',skills_covered:['Linux']}]};courseSearch='';courseSort='earliest'`,context);
        for(const fn of listeners.input)fn({target:{id:'course-search',value:'python'}});
        assert.equal(count.textContent,'2 of 3 courses');
        assert.ok(results.innerHTML.indexOf('Earlier Python')<results.innerHTML.indexOf('Later Python'));
        assert.doesNotMatch(results.innerHTML,/Unrelated/);
        for(const fn of listeners.change)fn({target:{id:'course-sort',value:'latest'}});
        assert.equal(count.textContent,'2 of 3 courses');
        assert.ok(results.innerHTML.indexOf('Later Python')<results.innerHTML.indexOf('Earlier Python'));
        for(const fn of listeners.input)fn({target:{id:'course-search',value:''}});
        assert.equal(count.textContent,'3 of 3 courses');
        assert.match(results.innerHTML,/Unrelated/);
    } finally {
        context.document.querySelector=original;
        vm.runInContext(`courseSearch='';courseSort='earliest'`,context);
    }
});

test('admin user profile expands professional details with safe Markdown and protected states', () => {
    const u={id:'abc',role:'candidate',status:'active',full_name:'<img src=x>',email:'test@example.test',professional_profile:{headline:'<script>x</script>',district:'Central',preferred_work_mode:'Hybrid',skills:[{name:'Azure',tier:'claimed'}],about_me:'## Intro\n\n**Cloud** <svg>'}};
    const html=context.adminProfileCell(u);
    assert.match(html,/<summary>&lt;img src=x&gt;/);
    assert.match(html,/View profile/);
    assert.match(html,/&lt;script&gt;x&lt;\/script&gt;/);
    assert.match(html,/Azure · claimed/);
    assert.match(html,/<h5>Intro<\/h5>/);
    assert.match(html,/<strong>Cloud<\/strong> &lt;svg&gt;/);
    assert.doesNotMatch(html,/<(?:script|img|svg)\b/);
    for(const status of ['pending','disabled'])assert.doesNotMatch(context.adminProfileCell({...u,status}),/<details/);
    assert.doesNotMatch(context.adminProfileCell({...u,role:'admin'}),/<details/);
    assert.match(context.adminProfileCell({...u,role:'vendor',org_name:'Academy'}),/Organisation:<\/strong> Academy/);
    assert.doesNotMatch(context.adminProfileCell({...u,role:'vendor'}),/Preferred work mode:|Azure · claimed/);
    context.adminProfileFixture=u;
    assert.match(vm.runInContext(`w={users:[adminProfileFixture]};userSearch='';adminUserRows()`,context),/View profile/);
});


test('talent search and selected-job sorting preserve anonymous profiles and escape text', () => {
    const profiles=[{alias:'Talent aa',headline:'<script>Cloud</script>',skills:[{name:'Azure'}],district:'Central',preferred_work_mode:'Hybrid',talent_key:'a'.repeat(64),job_matches:{'5':{score:60,status:'Available'}}},{alias:'Talent bb',headline:'Python engineer',skills:[{name:'Azure'},{name:'Python'}],talent_key:'b'.repeat(64),job_matches:{'5':{score:90,status:'Pending'}}}];
    const ids=(q,job,order)=>Array.from(context.filterTalent(profiles,q,job,order),c=>c.alias);
    assert.deepEqual(ids('azure','5','match'),['Talent bb','Talent aa']);
    assert.deepEqual(ids('AZURE python','5','match'),['Talent bb']);
    assert.deepEqual(ids('azure','5','alias'),['Talent aa','Talent bb']);
    context.talentFixture=profiles;
    try {
        const html=vm.runInContext(`w={user:{role:'employer'},jobs:[{id:5,title:'Cloud'},{id:6,title:'Closed',status:'closed'}],candidates:talentFixture,invitations:[{alias:'Talent aa',job_title:'Cloud',status:'Pending',created_at:'2026'}]};page='Talent pool';talentJob='5';talentSearch='';talentSort='match';content()`,context);
        assert.match(html,/Highest skills alignment/);assert.match(html,/90%/);assert.match(html,/Invite to apply/);assert.match(html,/Sent invitations/);assert.doesNotMatch(html,/<script>/);assert.doesNotMatch(html,/<option value="6"/);
        assert.equal((html.match(/data-action="invite-talent"/g)||[]).length,1);
    } finally {vm.runInContext(`talentJob='';talentSearch='';talentSort='match'`,context);}
});
test('candidate invitation renders explicit apply/decline only while pending', () => {
    const rows=[{id:1,job_title:'Cloud <img>',company:'Acme',status:'Pending',created_at:'2026'},{id:2,job_title:'Linux',company:'Acme',status:'Unavailable',created_at:'2026'}];
    context.inviteFixture=rows;
    const html=vm.runInContext(`w={invitations:inviteFixture};candidateInvitations()`,context);
    assert.match(html,/Accept &amp; apply/);assert.match(html,/data-action="decline-invitation" data-id="1"/);assert.doesNotMatch(html,/data-action="accept-invitation" data-id="2"/);assert.doesNotMatch(html,/<img>/);
});
