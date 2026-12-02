'use strict';
const root=document.querySelector('#app');const toast=document.querySelector('#toast');
let w=null,page='Overview',register=false,stream=null,filter='',dark=localStorage.getItem('sp-theme')==='dark',busy=false,refreshTimer,editingJob=null,editingCourse=null,editingUser=null,userSearch='',courseSearch='',courseSort='earliest',talentSearch='',talentJob='',talentSort='match';
const esc=x=>String(x??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
// Restricted Markdown: only fixed HTML tags; all user text goes through esc().
function markdownInline(value) {
    const pattern = /(`[^`\n]+`|\*\*[^*\n]+\*\*|\*[^*\n]+\*)/g;
    let html = '', end = 0;
    for (const m of value.matchAll(pattern)) {
        html += esc(value.slice(end, m.index));
        const token = m[0];
        if (token.startsWith('`')) html += `<code>${esc(token.slice(1, -1))}</code>`;
        else if (token.startsWith('**')) html += `<strong>${esc(token.slice(2, -2))}</strong>`;
        else html += `<em>${esc(token.slice(1, -1))}</em>`;
        end = m.index + token.length;
    }
    return html + esc(value.slice(end));
}
function renderMarkdown(value) {
    const lines = String(value ?? '').replace(/\r\n?/g, '\n').split('\n');
    const blocks = [];
    let paragraph = [], list = [], listType = '', start = 1;
    function flushParagraph() {
        if (paragraph.length) blocks.push(`<p>${paragraph.map(markdownInline).join('<br>')}</p>`);
        paragraph = [];
    }
    function flushList() {
        if (list.length) blocks.push(`<${listType}${listType === 'ol' && start !== 1 ? ` start="${start}"` : ''}>${list.map(item => `<li>${markdownInline(item)}</li>`).join('')}</${listType}>`);
        list = []; listType = ''; start = 1;
    }
    for (const line of lines) {
        const heading = line.match(/^\s{0,3}(#{1,6})\s+(.+)$/);
        const unordered = line.match(/^\s{0,3}[-*+•]\s+(.+)$/);
        const ordered = line.match(/^\s{0,3}(\d{1,9})\.\s+(.+)$/);
        if (!line.trim()) { flushParagraph(); flushList(); }
        else if (heading) {
            flushParagraph(); flushList();
            const level = Math.min(6, 3 + heading[1].length);
            blocks.push(`<h${level}>${markdownInline(heading[2])}</h${level}>`);
        } else if (/^\s{0,3}(?:-{3,}|\*{3,}|_{3,})\s*$/.test(line)) {
            flushParagraph(); flushList(); blocks.push('<hr>');
        } else if (unordered || ordered) {
            flushParagraph();
            const type = unordered ? 'ul' : 'ol';
            if (type !== listType) { flushList(); listType = type; start = ordered ? Number(ordered[1]) : 1; }
            list.push(unordered ? unordered[1] : ordered[2]);
        } else { flushList(); paragraph.push(line); }
    }
    flushParagraph(); flushList();
    return blocks.join('');
}
function markdownEditor(value = '', kind = 'job') {
    const course = kind === 'course';
    const rfq = kind === 'rfq';
    const about = kind === 'about';
    const id = about ? 'about-me' : rfq ? 'rfq-description' : course ? 'course-description' : 'job-description';
    const label = about ? 'About me' : rfq ? 'Request description' : course ? 'Course description' : 'Job description';
    const fieldName = about ? 'about_me' : course || rfq ? 'description' : 'summary';
    const placeholder = about ? '## About me&#10;&#10;Introduce your professional background or organisation.' : rfq ? '## Training Requirements&#10;&#10;Describe the requested scope here.' : course ? '## Course Overview&#10;&#10;Describe the training here.' : '## Position Summary&#10;&#10;Describe the role here.';
    const actions = [['bold','Bold'],['italic','Italic'],['heading','Heading'],['bullet','Bullets'],['number','Numbered'],['code','Code'],['divider','Divider']];
    return `<div class="markdown-editor"><label for="${id}">${label}</label><p class="hint" id="${id}-help">Markdown supported · maximum 3,000 characters. Select text and use the toolbar, or type Markdown directly.</p><div class="markdown-toolbar" role="group" aria-label="Description editor">${['Write','Preview'].map((label,i)=>`<button type="button" class="secondary" data-md-action="${label.toLowerCase()}" aria-pressed="${i===0}">${label}</button>`).join('')}</div><div class="markdown-write"><div class="markdown-toolbar" role="group" aria-label="Markdown formatting">${actions.map(([action,label])=>`<button type="button" class="secondary" data-md-action="${action}">${label}</button>`).join('')}</div><textarea id="${id}" name="${fieldName}" rows="8" maxlength="3000" ${course||rfq||about?'':'required'} aria-describedby="${id}-help" placeholder="${placeholder}">${esc(value)}</textarea></div><div class="description markdown-content markdown-preview" aria-label="${label} preview" hidden></div></div>`;
}
function showMarkdownPreview(editor, preview) {
    const field = editor.querySelector('textarea');
    const pane = editor.querySelector('.markdown-preview');
    pane.innerHTML = renderMarkdown(field.value) || '<p class="muted">Nothing to preview yet.</p>';
    pane.hidden = !preview;
    editor.querySelector('.markdown-write').hidden = preview;
    editor.querySelector('[data-md-action="write"]').setAttribute('aria-pressed', String(!preview));
    editor.querySelector('[data-md-action="preview"]').setAttribute('aria-pressed', String(preview));
}
function editMarkdown(editor, action) {
    const field = editor.querySelector('textarea');
    if (action === 'write' || action === 'preview') {
        showMarkdownPreview(editor, action === 'preview');
        field.form.dataset.dirty = '1';
        if (action === 'write') field.focus();
        return;
    }
    const start = field.selectionStart, end = field.selectionEnd;
    const selected = field.value.slice(start, end);
    let replacement, selectionStart = start, selectionEnd;
    const wrappers = {bold:['**','**','bold text'], italic:['*','*','italic text'], code:['`','`','code']};
    if (Object.hasOwn(wrappers, action)) {
        const [left,right,example] = wrappers[action];
        replacement = left + (selected || example) + right;
        selectionStart += left.length;
        selectionEnd = selectionStart + (selected || example).length;
    } else {
        const before = start > 0 && field.value[start-1] !== '\n' ? '\n' : '';
        const after = end < field.value.length && field.value[end] !== '\n' ? '\n' : '';
        let body;
        if (action === 'heading') body = '## ' + (selected || 'Heading');
        else if (action === 'bullet' || action === 'number') body = (selected || 'List item').split('\n').map((line,i)=>(action==='bullet' ? '- ' : `${i+1}. `)+line).join('\n');
        else if (action === 'divider') body = '---';
        else return;
        replacement = before + body + after;
        selectionEnd = start + replacement.length;
    }
    if (field.value.length - (end-start) + replacement.length > field.maxLength) { message('Description cannot exceed 3,000 characters.', true); return; }
    field.setRangeText(replacement,start,end,'end');
    field.focus(); field.setSelectionRange(selectionStart,selectionEnd);
    field.dispatchEvent(new Event('input',{bubbles:true}));
}
const money=x=>new Intl.NumberFormat('en-SG',{style:'currency',currency:'SGD',maximumFractionDigits:0}).format(Number(x)||0);
const names={candidate:'Job seeker',vendor:'Training provider',employer:'Employer',admin:'Administrator'};
const nav={candidate:['Overview','Find jobs','My skills','Training','My activity','Job alerts','Notifications','Profile'],employer:['Overview','My jobs','Applicants','Talent pool','RFQs & quotes','Notifications','Profile'],vendor:['Overview','My courses','Bookings','RFQs & quotes','Notifications','Profile'],admin:['Overview','Users','Audit log','Notifications','Profile']};
const brand='<span class="brandmark">↗</span><span>SkillPulse <b>SG</b></span>';
function message(s,error=false){toast.textContent=s;toast.className=error?'show error':'show';clearTimeout(toast.timer);toast.timer=setTimeout(()=>toast.className='',4500);}
async function api(path,data){const options=data===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json','X-SkillPulse-Request':'1'},body:JSON.stringify(data)};const r=await fetch(path,options);const j=await r.json();if(!r.ok)throw new Error(j.error||'Request failed');return j;}
function theme(){document.documentElement.dataset.theme=dark?'dark':'light';}theme();
function connect(){if(stream)stream.close();stream=new EventSource('/api/events');stream.addEventListener('refresh',()=>{clearTimeout(refreshTimer);refreshTimer=setTimeout(async()=>{if(busy||!w?.authenticated)return;try{const fresh=await api('/api/bootstrap');if(!fresh.authenticated){w=fresh;editingJob=null;editingCourse=null;editingUser=null;render();return;}w=fresh;const focused=document.activeElement;if(!editingJob&&!editingCourse&&!editingUser&&!focused?.matches('input,textarea,select')&&!root.querySelector('form[data-dirty="1"]'))render();else updateNotice();}catch{}},350);});}
function updateNotice(){const n=document.querySelector('#unread');if(n)n.textContent=w.notifications.filter(x=>!x.is_read).length||'';}
async function load(){w=await api('/api/bootstrap');if(w.authenticated){if(!nav[w.user.role].includes(page))page='Overview';}else {editingJob=null;editingCourse=null;editingUser=null;userSearch='';if(stream){stream.close();stream=null;}}render();}
function input(label,name,type='text',value='',extra=''){return `<label>${esc(label)}<input name="${name}" type="${type}" value="${esc(value)}" ${extra}></label>`;}
function select(label,name,options,value=''){return `<label>${esc(label)}<select name="${name}">${options.map(x=>{const [v,l]=Array.isArray(x)?x:[x,x];return `<option value="${esc(v)}" ${v===value?'selected':''}>${esc(l)}</option>`}).join('')}</select></label>`;}
function area(label,name,value='',extra=''){return `<label>${esc(label)}<textarea name="${name}" rows="3" ${extra}>${esc(value)}</textarea></label>`;}
function check(label,name,checked=false){return `<label class="check"><input type="checkbox" name="${name}" ${checked?'checked':''}>${esc(label)}</label>`;}
function btn(label,action,id='',kind='primary'){return `<button type="button" class="${kind}" data-action="${action}" data-id="${esc(id)}">${esc(label)}</button>`;}
function form(path,body,label='Save changes',className=''){return `<form data-path="${path}" class="${className}">${body}<div class="form-actions"><button type="submit" class="primary">${esc(label)}</button></div></form>`;}
function panel(title,body,subtitle=''){return `<section class="panel"><h2>${esc(title)}</h2>${subtitle?`<p class="muted">${esc(subtitle)}</p>`:''}${body}</section>`;}
function empty(s){return `<div class="empty">${esc(s)}</div>`;}
function tags(values){return `<div class="tags">${values.map(s=>`<span class="tag">${esc(s)}</span>`).join('')}</div>`;}
function status(s){return `<span class="status ${['active','Confirmed','Shortlisted','Offer extended'].includes(s)?'positive':''}">${esc(s)}</span>`;}
function table(headers,rows){return rows.length?`<div class="table-scroll"><table><thead><tr>${headers.map(h=>`<th>${esc(h)}</th>`).join('')}</tr></thead><tbody>${rows.map(r=>`<tr>${r.map(c=>`<td>${c}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`:empty('No records yet.');}
function auth(){return `<main class="auth-layout"><section class="auth-intro"><div class="brand">${brand}</div><div><div class="eyebrow">CAREER & SKILLS DEVELOPMENT</div><h1>Build skills.<br>Find your next<br>opportunity.</h1><p>Connect with jobs, training and talent in one simple workspace.</p><div class="intro-note">Skills matching · Training discovery · Career growth</div></div><small>SkillPulse SG · Capstone edition</small></section><section class="auth-main"><div class="auth-card"><div class="mobile-brand brand">${brand}</div><div class="eyebrow">YOUR WORKSPACE</div><h1>${register?'Create your account':'Welcome back'}</h1><p class="muted">${register?'Choose an account type to get started.':'Sign in with your email and password.'}</p><form id="auth-form" data-path="/api/auth/${register?'register':'login'}">${register?input('Full name','full_name','text','','required maxlength="100" autocomplete="name"')+select('Account type','role',[['candidate','Job seeker'],['vendor','Training provider'],['employer','Employer']],'candidate')+'<div id="org-field" hidden>'+input('Organisation name','org_name','text','','maxlength="150"')+'<p class="hint">Business accounts require administrator approval.</p></div>':''}${input('Email address','email','email','','required autocomplete="email" maxlength="254"')}${input('Password','password','password','',`required autocomplete="${register?'new-password':'current-password'}" maxlength="128" ${register?'minlength="12"':''}`)}${register?input('Confirm password','confirm_password','password','','required minlength="12" autocomplete="new-password"')+'<p class="hint">Use at least 12 characters. Do not reuse another account password.</p>':''}<button class="primary wide" type="submit">${register?'Create account':'Sign in'}</button></form><p class="auth-switch">${register?'Already have an account?':'New to SkillPulse?'} ${btn(register?'Sign in':'Create an account','toggle-auth','','link')}</p><p class="hint">Your account is independent of government identity services. Training fee estimates are illustrative.</p></div></section></main>`;}
function render(){if(!w?.authenticated){courseSearch='';courseSort='earliest';talentSearch='';talentJob='';talentSort='match';root.innerHTML=auth();return;}const u=w.user;const icons={'Overview':'▦','Find jobs':'⌕','My skills':'◇','Training':'▤','My activity':'▣','Job alerts':'◉','Notifications':'◌','Profile':'○','My jobs':'▤','Applicants':'♙','Talent pool':'♧','RFQs & quotes':'≡','My courses':'▤','Bookings':'▣','Users':'♙','Audit log':'≡'};root.innerHTML=`<div class="shell"><aside class="sidebar"><div class="brand">${brand}</div><div class="role-label">${esc(names[u.role])} workspace</div><nav aria-label="Main navigation">${nav[u.role].map(n=>`<button class="nav-button ${page===n?'selected':''}" data-action="nav" data-id="${esc(n)}"><span class="nav-icon">${icons[n]||'·'}</span>${esc(n)}${n==='Notifications'?'<span id="unread" class="unread"></span>':''}</button>`).join('')}</nav><div class="side-bottom"><div class="account"><div class="avatar">${esc(u.full_name.slice(0,2).toUpperCase())}</div><div><strong>${esc(u.full_name)}</strong><small>${esc(names[u.role])}</small></div></div>${btn('Sign out','logout','','secondary')}</div></aside><main class="main"><header class="topbar"><div><div class="eyebrow">WORKSPACE</div><h1>${esc(page)}</h1></div><div class="top-actions">${btn(dark?'Light mode':'Dark mode','theme','','secondary')}${btn('Refresh','refresh','','secondary')}</div></header><div class="content">${content()}</div><footer>SkillPulse SG · Demonstration platform · Singapore</footer></main></div>`;updateNotice();}
function metrics(items){return `<div class="metrics">${items.map(([v,l])=>`<div class="metric"><span>${esc(l)}</span><strong>${esc(v)}</strong></div>`).join('')}</div>`;}
function jobCard(m){const j=m.job;return `<article class="item-card"><div class="item-top"><div><div class="eyebrow">${esc(j.sector||'JOB OPPORTUNITY')}</div><h3>${esc(j.title)}</h3><p class="muted">${esc(j.company)} · ${esc(j.district)} · ${esc(j.work_mode)}</p></div><div class="score">${m.match_score}%<small>match</small></div></div><p>${money(j.salary_min_sgd)} – ${money(j.salary_max_sgd)} / month</p><div class="description markdown-content">${renderMarkdown(j.summary)}</div>${businessProfile(j.business_profile,'View employer profile')}${m.is_one_skill_away?'<span class="status positive">One skill away</span>':''}<details><summary>Match details & skills gap</summary><p>Skills ${m.breakdown.skills}/75 · Salary ${m.breakdown.salary}/15 · Location / work mode ${m.breakdown.location}/10</p><p><strong>Matching skills</strong></p>${tags(m.matched_skills.map(s=>s.name))}<p><strong>Missing skills</strong></p>${tags(m.missing_skills.map(s=>s.name))}${m.recommended_courses.length?'<p><strong>Recommended training</strong></p>'+m.recommended_courses.map(c=>`<div class="recommend">${esc(c.title)}<small>Unlocks ${esc(c.unlocks_skill)} · projected +${c.projected_gain_pct} points · estimated ${money(c.subsidy.net_out_of_pocket_sgd)}</small>${c.description?`<details><summary>Course description</summary>${courseDescription(c)}</details>`:''}${businessProfile(c.business_profile,'View provider profile')}${courseBookingAction(c,'Book course','secondary')}</div>`).join(''):''}</details><div class="item-actions">${w.applications.some(a=>a.job_id===j.id)?status('Applied'):btn('Apply for job','apply',j.id)}</div></article>`;}
function courseBookingAction(c,label='Request booking',kind='primary'){return w.bookings.some(b=>b.course_id===c.id)?status('Booked'):c.status==='closed'?status('Closed'):c.seats_filled>=c.seats_total?status('Full'):btn(label,'book',c.id,kind);}
function courseDescription(c){return c.description?`<div class="description markdown-content">${renderMarkdown(c.description)}</div>`:'';}
function courseCard(c){const vendor=w.user.role==='vendor',closed=c.status==='closed';return `<article class="item-card"><div class="item-top"><div><div class="eyebrow">TRAINING COURSE</div><h3>${esc(c.title)}</h3><p class="muted">${esc(c.provider)} · ${esc(c.duration)}</p></div><div class="score">${money(c.subsidy?.net_out_of_pocket_sgd??c.full_fee_sgd)}<small>${c.subsidy?'estimated fee':'full fee'}</small></div></div>${vendor?status(closed?'Closed':'active'):''}${tags(c.skills_covered||[])}${courseDescription(c)}${!vendor?businessProfile(c.business_profile,'View provider profile'):''}<p class="muted">Next intake date: ${esc(intakeLabel(c.next_intake))} · ${c.seats_total-c.seats_filled} seats left</p>${c.subsidy?`<details><summary>Fee estimate</summary><p>Full fee ${money(c.full_fee_sgd)} · illustrative subsidy ${c.subsidy.ssg_subsidy_pct}% · self-reported credits applied ${money(c.subsidy.skillsfuture_used_sgd+c.subsidy.levelup_used_sgd)}.</p><p class="hint">Not verified, not a grant or payment confirmation.</p></details>`:''}<div class="item-actions">${w.user.role==='candidate'?courseBookingAction(c):vendor?`<div class="management-actions">${btn('Edit course','edit-course',c.id,'secondary')}${btn(closed?'Reopen course':'Close course',closed?'reopen-course':'close-course',c.id,'secondary')}</div><p class="hint">${w.bookings.filter(b=>b.course_id===c.id).length} booking(s) · ${c.seats_filled} confirmed seat(s)</p>`:''}</div></article>`;}
function overview(){const u=w.user;let stats,body;if(u.role==='candidate'){stats=[[w.matches.length,'Job matches'],[u.skills.length,'My skills'],[w.applications.length,'Applications'],[w.bookings.length,'Course bookings']];body=panel('Recommended jobs',w.matches.slice(0,3).map(jobCard).join('')||empty('No job listings yet.'),'Based on your skills and preferences.')+panel('Your next step',`<p>Keep your skills up to date to improve your match recommendations.</p>${btn('Update my skills','nav','My skills')}`);}else if(u.role==='employer'){stats=[[w.jobs.length,'Published jobs'],[w.applications.length,'Applicants'],[w.rfqs.length,'RFQs'],[w.quotes.length,'Supplier quotes']];body=panel('Manage your hiring',`<p>Publish jobs, review applicants and connect with training providers.</p>${btn('Publish a job','nav','My jobs')} ${btn('Review applicants','nav','Applicants','secondary')}`);}else if(u.role==='vendor'){stats=[[w.courses.length,'Published courses'],[w.bookings.length,'Booking requests'],[w.rfqs.length,'Open RFQs'],[w.quotes.length,'My quotes']];body=panel('Manage your training',`<p>Publish courses, confirm learner bookings and quote on corporate training requests.</p>${btn('Publish a course','nav','My courses')} ${btn('Review bookings','nav','Bookings','secondary')}`);}else{stats=Object.entries(w.metrics).map(([k,v])=>[v,k[0].toUpperCase()+k.slice(1)]);body=panel('Account administration',`<p>${w.users.filter(u=>u.status==='pending').length} accounts await approval.</p>${btn('Manage users','nav','Users')} ${btn('Review audit log','nav','Audit log','secondary')}`);}return `<section class="hero"><div><div class="eyebrow">SKILLPULSE SG</div><h2>Welcome, ${esc(u.full_name.split(' ')[0])}.</h2><p>${u.role==='candidate'?'Your next career opportunity starts here.':'Everything you need, in one workspace.'}</p></div><span class="hero-icon">↗</span></section>${metrics(stats)}${body}`;}
function identityFields(u){return input('Full name','full_name','text',u.full_name,'required maxlength="100" autocomplete="name"')+input('Email address','email','email',u.email,'required maxlength="254" autocomplete="email"')+(['employer','vendor'].includes(u.role)?input(u.role==='employer'?'Company name':'Organisation name','org_name','text',u.org_name,'required maxlength="150" autocomplete="organization"'):'');}
function currentPassword(label='Current password'){return input(label,'current_password','password','','required maxlength="128" autocomplete="current-password"');}
function aboutPanel(u){
    if(!['candidate','employer','vendor'].includes(u.role))return '';
    const audience={candidate:'employers and training providers you have applied to or booked with, including existing records',employer:'candidates viewing your jobs and vendors viewing your RFQs',vendor:'candidates viewing your training courses and employers receiving your quotations'}[u.role];
    return panel('Professional introduction',form('/api/profile',markdownEditor(u.about_me||'','about')+check('Share my About me with '+audience,'share_about_me',u.share_about_me===true)+'<p class="hint">Optional. Only this introduction is shared by this setting. Do not include confidential information, identity numbers, or private contact details. Turning sharing off hides it on refresh; it does not recall previously viewed content.</p>','Save About me'));
}
function profile(){const u=w.user;return panel('Account details',`<p class="muted">Account role: ${esc(names[u.role])}</p>`+form('/api/account/profile',identityFields(u)+currentPassword()+`<p class="hint">Changing email signs you out of all sessions. Use an email you control; ownership is not verified by this capstone app.</p>`,'Save profile'))+panel('Account security',form('/api/account/password',currentPassword()+input('New password','new_password','password','','required minlength="12" maxlength="128" autocomplete="new-password"')+input('Confirm new password','confirm_password','password','','required minlength="12" maxlength="128" autocomplete="new-password"')+'<p class="hint">Use 12–128 characters. All sessions are revoked after a password change.</p>','Change password'))+aboutPanel(u)+panel('Preferences',form('/api/profile',input('Headline','headline','text',u.headline,'maxlength="150"')+input('Preferred district','district','text',u.district,'maxlength="80"')+(u.role==='candidate'?select('Preferred work mode','preferred_work_mode',['Hybrid','Remote','On-site'],u.preferred_work_mode)+input('Target monthly salary (SGD)','target_salary_sgd','number',u.target_salary_sgd,'min="0" max="100000" required')+check('Allow employers to discover my anonymised skills profile and invite me to apply for jobs','discoverable',u.discoverable)+check('Share my professional profile (headline, skills, district and work mode) with employers and training providers I have applied to or booked with, including existing records','share_related_profile',u.share_related_profile===true)+'<p class="hint">Optional. Turn off talent discovery to cancel pending invitations. Avoid identifying information in your headline or skills. Turn off professional profile sharing to stop sharing these extra fields. Name and email remain available for existing applications and bookings. Age, residency, credits and salary preferences are not shared.</p>':'')))+panel('Share SkillPulse',`<p class="muted">Scan this QR code to open the app. A public or LAN address must be configured for other devices.</p><img class="share-qr" src="/api/share/qr.png" alt="QR code to open SkillPulse SG">`)+(u.role==='candidate'?panel('Training fee estimate settings',form('/api/profile',`<p class="hint">All values are self-reported. This is not an official eligibility or credit balance check.</p>`+select('Residency category','residency',[['Unknown','Prefer not to say'],['SC','Singapore citizen'],['PR','Permanent resident'],['Other','Other']],u.residency)+input('Age','age','number',u.age,'min="18" max="100" required')+input('Estimated SkillsFuture credit (SGD)','skillsfuture_credit_sgd','number',u.skillsfuture_credit_sgd,'min="0" max="100000" required')+input('Estimated Level-Up credit (SGD)','levelup_credit_sgd','number',u.levelup_credit_sgd,'min="0" max="100000" required'),'Save estimate settings')):'');}
function employerJobs(){
    const j=w.jobs.find(x=>x.id===editingJob), v=j||{};
    const fields=`<div class="form-grid">${input('Job title','title','text',v.title||'','required maxlength="200"')}${input('Sector','sector','text',v.sector||'','required maxlength="200"')}${input('District','district','text',v.district||'','required maxlength="200"')}${select('Work mode','work_mode',['Hybrid','Remote','On-site'],v.work_mode||'Hybrid')}${input('Minimum monthly salary (SGD)','salary_min_sgd','number',v.salary_min_sgd??3500,'min="0" max="100000" required')}${input('Maximum monthly salary (SGD)','salary_max_sgd','number',v.salary_max_sgd??5500,'min="0" max="100000" required')}</div>${markdownEditor(v.summary||'')}${input('Required skills (comma-separated)','skills','text',(v.required_skills||[]).map(x=>x.name).join(', '),'required')}`;
    return panel(j?'Edit published job':'Publish a job',`<div id="job-editor">${form(j?`/api/jobs/${j.id}/edit`:'/api/jobs',fields,j?'Save changes':'Publish job')}${j?`<div class="management-actions">${btn('Cancel edit','cancel-job-edit','','secondary')}</div>`:''}</div>`)+panel('Published jobs',w.jobs.map(job=>{
        const closed=job.status==='closed';
        return `<article class="item-card"><div class="item-top"><div><h3>${esc(job.title)}</h3><p>${esc(job.company)} · ${money(job.salary_min_sgd)}–${money(job.salary_max_sgd)}</p></div>${status(closed?'Closed':'active')}</div>${tags(job.required_skills.map(x=>x.name))}<div class="description markdown-content">${renderMarkdown(job.summary)}</div><div class="management-actions">${btn('Edit job','edit-job',job.id,'secondary')}${btn(closed?'Reopen job':'Close job',closed?'reopen-job':'close-job',job.id,'secondary')}</div><p class="hint">${w.applications.filter(a=>a.job_id===job.id).length} application(s)</p></article>`;
    }).join('')||empty('No jobs published yet.'));
}
function isIntakeDate(value){
    if(typeof value!=='string'||!/^\d{4}-\d{2}-\d{2}$/.test(value)||value.startsWith('0000-'))return false;
    const d=new Date(value+'T00:00:00Z');
    return !Number.isNaN(d.getTime())&&d.toISOString().slice(0,10)===value;
}
function intakeLabel(value){
    return isIntakeDate(value)?new Intl.DateTimeFormat('en-SG',{day:'numeric',month:'short',year:'numeric',timeZone:'UTC'}).format(new Date(value+'T00:00:00Z')):(value||'Not specified');
}
// Search only the candidate's already-authorised course catalogue. Keep unknown
// legacy intake dates at the end in both directions; never infer a year.
function filterTrainingCourses(courses, query='', order='earliest'){
    const terms=String(query).trim().toLowerCase().split(/\s+/).filter(Boolean);
    const matches=courses.filter(c=>{
        const searchable=[c.title,c.provider,...(c.skills_covered||[])].join(' ').toLowerCase();
        return terms.every(term=>searchable.includes(term));
    });
    return matches.sort((a,b)=>{
        const ad=isIntakeDate(a.next_intake),bd=isIntakeDate(b.next_intake);
        if(ad!==bd)return ad?-1:1;
        if(!ad)return 0;
        const cmp=a.next_intake<b.next_intake?-1:a.next_intake>b.next_intake?1:0;
        return order==='latest'?-cmp:cmp;
    });
}
function trainingResults(){
    const courses=filterTrainingCourses(w.courses,courseSearch,courseSort);
    return {count:`${courses.length} of ${w.courses.length} courses`,html:courses.map(courseCard).join('')||empty(w.courses.length?'No matching courses. Try a different search.':'No courses available yet.')};
}
function trainingPage(){
    const results=trainingResults();
    const controls=`<div class="form-grid"><label>Search by title, provider or skill<input id="course-search" type="search" value="${esc(courseSearch)}" placeholder="e.g. Azure, Generation Singapore"></label><label>Sort by next intake date<select id="course-sort"><option value="earliest" ${courseSort==='earliest'?'selected':''}>Earliest first</option><option value="latest" ${courseSort==='latest'?'selected':''}>Latest first</option></select></label></div>`;
    return panel('Explore courses',`<div class="notice">Fee estimates use self-reported eligibility and example subsidy rules. Confirm actual funding with the provider.</div>${controls}<p id="course-count" class="muted" role="status">${esc(results.count)}</p><p class="hint">Courses without a standard intake date appear last.</p><div id="course-results">${results.html}</div>`);
}
function updateTrainingResults(){
    const results=trainingResults();
    document.querySelector('#course-count').textContent=results.count;
    document.querySelector('#course-results').innerHTML=results.html;
}
function intakeField(v){
    const current=v.next_intake||'',valid=isIntakeDate(current),legacy=current&&!valid;
    return `<div>${input('Next intake date','next_intake','date',valid?current:'',legacy?'':'required')}${legacy?`<p class="hint">Existing intake: ${esc(current)}. Leave blank to keep it, or select a date to replace it. Move any venue or delivery notes into the description if needed.</p>`:''}</div>`;
}
function vendorCourses(){
    const c=w.courses.find(x=>x.id===editingCourse), v=c||{};
    const fields=`<div class="form-grid">${input('Course title','title','text',v.title||'','required maxlength="200"')}${input('Duration','duration','text',v.duration||'','required maxlength="200"')}${input('Full fee (SGD)','full_fee_sgd','number',v.full_fee_sgd??1500,'min="0" max="100000" step="0.01" required')}${input('Total seats','seats_total','number',v.seats_total??20,`min="${Math.max(1,v.seats_filled||0)}" max="1000" step="1" required`)}${intakeField(v)}${input('Skills covered (comma-separated)','skills','text',(v.skills_covered||[]).join(', '),'required')}</div>${c?`<p class="hint">${c.seats_filled} confirmed seat(s). Total seats cannot be below confirmed bookings.</p>`:''}${markdownEditor(v.description||'','course')}${check('Illustrative Level-Up eligible','levelup_eligible',v.levelup_eligible)}${check('Illustrative career conversion programme','wsg_ccp',v.wsg_ccp)}`;
    return panel(c?'Edit published course':'Publish a training course',`<div id="course-editor">${form(c?`/api/courses/${c.id}/edit`:'/api/courses',fields,c?'Save changes':'Publish course')}${c?`<div class="management-actions">${btn('Cancel edit','cancel-course-edit','','secondary')}</div>`:''}</div>`)+panel('Your courses',w.courses.map(courseCard).join('')||empty('No courses published yet.'));
}
function adminProfileCell(u){
    const identity=`${esc(u.full_name)}<small class="block">${esc(u.email)}</small>`;
    const p=u.professional_profile;
    if(u.status!=='active'||u.role==='admin'||!p)return identity;
    return `<details class="person-profile"><summary>${identity}<small class="block">View profile</small></summary><p><strong>Headline:</strong> ${esc(p.headline||'Not provided')}</p><p><strong>Preferred district:</strong> ${esc(p.district||'Not provided')}</p>${u.org_name?`<p><strong>Organisation:</strong> ${esc(u.org_name)}</p>`:''}${u.role==='candidate'?`<p><strong>Preferred work mode:</strong> ${esc(p.preferred_work_mode||'Not provided')}</p><p><strong>Skills:</strong></p>${tags((p.skills||[]).map(s=>s.name+' · '+s.tier))||'<p class="hint">No skills added.</p>'}`:''}${aboutDescription(p)||'<p class="hint">No shared About me available.</p>'}</details>`;
}
function adminUserRows(){
    const q=userSearch.trim().toLowerCase();
    return table(['Name / email','Role','Organisation','Status','Action'],w.users.filter(x=>[x.full_name,x.email,x.org_name,x.role].join(' ').toLowerCase().includes(q)).map(x=>[adminProfileCell(x),esc(names[x.role]),esc(x.org_name||'—'),status(x.status),x.role==='admin'?'Protected':`<div class="management-actions">${btn('Edit user','edit-user',x.id,'secondary')}</div>`+form(`/api/admin/users/${x.id}/status`,select('Account status','status',[['active','Active / approve'],['pending','Pending'],['disabled','Disabled']],x.status),'Save status','compact')]));
}
function adminUsers(){
    const target=w.users.find(x=>x.id===editingUser&&x.role!=='admin');
    return (target?panel('Edit user',`<div id="user-editor"><p class="muted">Role: ${esc(names[target.role])}</p>${form(`/api/admin/users/${target.id}/profile`,identityFields(target)+currentPassword('Your administrator password')+'<p class="hint">An email change revokes the user’s sessions. Confirm the new address with the user first.</p>','Save user')}<div class="management-actions">${btn('Cancel edit','cancel-user-edit','','secondary')}</div></div>`):'')+panel('Account management',`<label>Search users<input id="user-search" type="search" value="${esc(userSearch)}" placeholder="Name, email or organisation"></label><div id="user-results">${adminUserRows()}</div>`,'Business registration requires administrator approval. Administrator accounts are protected.');
}
function aboutDescription(p){return p?.about_me?`<div class="profile-about"><strong>About me</strong><div class="description markdown-content">${renderMarkdown(p.about_me)}</div></div>`:'';}
function businessProfile(p,label){
    if(!p)return '';
    return `<details class="person-profile"><summary>${esc(p.org_name)}<small class="block">${esc(label)}</small></summary><p><strong>Organisation:</strong> ${esc(p.org_name)}</p>${aboutDescription(p)||'<p class="hint">No shared introduction available.</p>'}</details>`;
}
function activityJobDetails(a){
    const j=a.job_details;
    if(!j)return esc(a.job_title);
    return `<details class="person-profile"><summary>${esc(a.job_title)}<small class="block">View job details</small></summary><p class="hint">Current listing details</p><p><strong>Listing status:</strong> ${status(j.status==='closed'?'Closed':'active')}</p><p><strong>Sector:</strong> ${esc(j.sector||'Not specified')}</p><p><strong>District:</strong> ${esc(j.district||'Not specified')}</p><p><strong>Work mode:</strong> ${esc(j.work_mode||'Not specified')}</p><p><strong>Salary:</strong> ${money(j.salary_min_sgd)} – ${money(j.salary_max_sgd)} / month</p><p><strong>Required skills</strong></p>${tags(j.required_skills||[])}<div class="description markdown-content">${renderMarkdown(j.summary)}</div></details>`;
}
function personProfile(record){
    const p=record.person_profile||{full_name:record.full_name,email:record.email};
    return `<details class="person-profile"><summary>${esc(p.full_name)}<small class="block">${esc(p.email)} · View profile</small></summary><p><strong>Contact:</strong> ${esc(p.email)}</p>${p.professional_shared?`<p><strong>Headline:</strong> ${esc(p.headline||'Not provided')}</p><p><strong>Preferred district:</strong> ${esc(p.district||'Not provided')}</p><p><strong>Work mode:</strong> ${esc(p.preferred_work_mode||'Not provided')}</p><p><strong>Skills</strong></p>${tags((p.skills||[]).map(x=>`${x.name} · ${x.tier}`))||''}${!p.skills?.length?'<p class="muted">No skills listed.</p>':''}`:'<p class="hint">The candidate has not shared additional professional profile details.</p>'}${aboutDescription(p)}</details>`;
}
function rfqDescription(r){return r.description?`<div class="description markdown-content">${renderMarkdown(r.description)}</div>`:'';}
function activeTalentJobs(){return (w.jobs||[]).filter(j=>(j.status||'active')==='active');}
function filterTalent(profiles,query,job,order){
    const terms=query.trim().toLowerCase().split(/\s+/).filter(Boolean);
    return profiles.filter(c=>terms.every(t=>[c.headline,c.district,c.preferred_work_mode,...(c.skills||[]).map(x=>x.name)].join(' ').toLowerCase().includes(t))).sort((a,b)=>{
        if(job&&order==='match')return (b.job_matches?.[job]?.score||0)-(a.job_matches?.[job]?.score||0)||a.alias.localeCompare(b.alias);
        return a.alias.localeCompare(b.alias);
    });
}
function talentResults(){
    const profiles=filterTalent(w.candidates||[],talentSearch,talentJob,talentSort);
    return {count:`${profiles.length} of ${(w.candidates||[]).length} talent profiles`,html:profiles.map(c=>{
        const match=c.job_matches?.[talentJob];
        return `<article class="item-card"><div class="item-top"><div><div class="eyebrow">ANONYMOUS TALENT</div><h3>${esc(c.alias)}</h3><p>${esc(c.headline||'Job seeker')}</p></div>${match?`<div class="score">${esc(match.score)}%<small>skills alignment</small></div>`:''}</div>${tags((c.skills||[]).map(x=>x.name))}<p class="muted">${esc(c.district||'Any')} · ${esc(c.preferred_work_mode||'Not specified')}</p>${match?match.status==='Available'?btn('Invite to apply','invite-talent',`${talentJob}:${c.talent_key}`):status(match.status):'<p class="hint">Select an active job to see alignment and invite.</p>'}</article>`;
    }).join('')||empty('No matching opted-in talent profiles.')};
}
function updateTalentResults(){const r=talentResults();const count=document.querySelector('#talent-count'),results=document.querySelector('#talent-results');if(count)count.textContent=r.count;if(results)results.innerHTML=r.html;}
function talentPage(){
    const jobs=activeTalentJobs();if(!jobs.some(j=>String(j.id)===talentJob))talentJob='';
    const r=talentResults();
    return panel('Discover talent',`<div class="form-grid"><label>Search by skills, headline or preferences<input id="talent-search" type="search" value="${esc(talentSearch)}" placeholder="e.g. Azure Python"></label><label>Match against your active job<select id="talent-job"><option value="">All talent profiles</option>${jobs.map(j=>`<option value="${esc(j.id)}" ${String(j.id)===talentJob?'selected':''}>${esc(j.title)}</option>`).join('')}</select></label><label>Sort by<select id="talent-sort"><option value="match" ${talentSort==='match'?'selected':''}>Highest skills alignment</option><option value="alias" ${talentSort==='alias'?'selected':''}>Talent alias</option></select></label></div><p class="hint">${jobs.length?'Select a job to see weighted skills alignment. Scores exclude private salary preferences and are not hiring decisions.':'Publish or reopen a job before inviting talent.'} One invitation per candidate and job, up to 20 per UTC day.</p><p class="muted" id="talent-count">${esc(r.count)}</p><div id="talent-results">${r.html}</div>`,'Only opted-in candidates are shown. Names, emails and About me remain hidden until separately authorised.')+panel('Sent invitations',table(['Talent','Job','Status','Sent'],(w.invitations||[]).map(i=>[esc(i.alias),esc(i.job_title),status(i.status),esc(i.created_at)])));
}
function candidateInvitations(){return panel('Recruitment invitations',(w.invitations||[]).map(i=>`<article class="item-card"><div class="item-top"><div>${activityJobDetails(i)}${businessProfile(i.company_profile||{org_name:i.company},'View company profile')}</div>${status(i.status)}</div><p class="muted">Invited ${esc(i.created_at)}</p>${i.status==='Pending'?`<div class="form-actions">${btn('Accept & apply','accept-invitation',i.id)}${btn('Decline','decline-invitation',i.id,'secondary')}</div><p class="hint">Accepting submits a job application and shares your name, email and match score with the employer.</p>`:''}</article>`).join('')||empty('No recruitment invitations yet.'),'Invitations are optional. Declining does not submit an application or reveal your identity.');}
function content(){const u=w.user;if(page==='Overview')return overview();if(page==='Profile')return profile();if(page==='Notifications')return panel('Notifications',`<div class="toolbar">${btn('Mark all as read','read','','secondary')}</div>`+(w.notifications.map(n=>`<article class="notification ${n.is_read?'':'new'}"><h3>${esc(n.title)}</h3><p>${esc(n.body)}</p><small>${esc(n.created_at)}</small></article>`).join('')||empty('You have no notifications yet.')));
if(page==='Find jobs'){const matches=w.matches.filter(m=>[m.job.title,m.job.company,m.job.sector,...m.job.required_skills.map(s=>s.name)].join(' ').toLowerCase().includes(filter.toLowerCase()));return panel('Explore job matches',`<label>Search by title, company or skill<input id="job-search" type="search" value="${esc(filter)}" placeholder="e.g. DevOps, Python"></label><div id="job-results">${matches.map(jobCard).join('')||empty('No matching jobs.')}</div>`,'Match scores are recommendations, not hiring decisions.');}
if(page==='My skills')return panel('Your skills',tags(u.skills.map(s=>`${s.name} · ${s.tier}`))+form('/api/profile',area('Skills (comma-separated)','skills',u.skills.map(s=>s.name).join(', ')),'Save skills'))+panel('Scan your resume',`<p class="muted">Upload a text, DOCX or basic PDF resume (max 1 MB). Recognised skills are added to your profile. Original file is not stored. PDF extraction is limited; text files work best.</p><form data-path="/api/resume/upload" id="resume"><label>Resume<input type="file" name="resume" accept=".txt,.md,.docx,.pdf" required></label><button class="primary">Scan resume</button></form>`);
if(page==='Training')return trainingPage();
if(page==='My activity')return candidateInvitations()+panel('Job applications',table(['Job','Company','Match','Status'],w.applications.map(a=>[activityJobDetails(a),businessProfile(a.company_profile||{org_name:a.company},'View company profile'),`${a.match_score}%`,status(a.status)])))+panel('Training bookings',table(['Course','Estimated fee','Status'],w.bookings.map(b=>[esc(b.course_title),money(b.estimated_fee),status(b.status)])));
if(page==='Job alerts')return panel('Create a job alert',form('/api/alerts',input('Keyword','keyword','text','','placeholder="DevOps"')+input('Minimum match (%)','min_score','number',70,'min="0" max="100" required'),'Create alert'))+panel('Your alerts',table(['Keyword','Minimum match','Action'],w.alerts.map(a=>[esc(a.keyword||'Any'),`${a.min_score}%`,btn('Remove','delete-alert',a.id,'secondary')])));
if(page==='My jobs')return employerJobs();
if(page==='Applicants')return panel('Applications for your jobs',table(['Applicant','Job','Match','Status','Update'],w.applications.map(a=>[personProfile(a),esc(a.job_title),`${a.match_score}%`,status(a.status),form(`/api/applications/${a.id}/status`,select('New status','status',['Submitted','Shortlisted','Offer extended','Rejected'],a.status),'Update','compact')])));
if(page==='Talent pool')return talentPage();
if(page==='My courses')return vendorCourses();
if(page==='Bookings')return panel('Bookings for your courses',table(['Learner','Course','Estimated fee','Status','Update'],w.bookings.map(b=>[personProfile(b),esc(b.course_title),money(b.estimated_fee),status(b.status),form(`/api/bookings/${b.id}/status`,select('New status','status',['Pending','Confirmed','Waitlisted','Rejected'],b.status),'Update','compact')])));
if(page==='RFQs & quotes'){if(u.role==='employer')return panel('Create a request for quotation',form('/api/rfqs',input('Request title','title','text','','required')+input('Category','category','text','Training')+input('Seats / units','units','number',15,'min="1" required')+input('Budget (SGD)','budget','number',10000,'min="0" required')+markdownEditor('','rfq')+'<p class="hint">All approved training providers can view this request. Do not include confidential or personal information.</p>','Publish RFQ'))+panel('Your RFQs',w.rfqs.map(r=>`<article class="item-card"><h3>${esc(r.title)}</h3><p class="muted">${esc(r.category)} · ${r.units} units · Budget ${money(r.budget)}</p>${rfqDescription(r)}</article>`).join('')||empty('No requests published yet.'))+panel('Supplier quotations',table(['Request','Supplier','Quote','Notes'],w.quotes.map(q=>[esc(q.title),businessProfile(q.supplier_profile||{org_name:q.org_name},'View supplier profile'),money(q.amount),esc(q.notes)])));return panel('Available requests',w.rfqs.map(r=>{const q=w.quotes.find(x=>x.rfq_id===r.id);return `<article class="item-card"><h3>${esc(r.title)}</h3><p>${esc(r.org_name)} · ${esc(r.category)} · ${r.units} units · Budget ${money(r.budget)}</p>${businessProfile(r.business_profile,'View employer profile')}${rfqDescription(r)}${form(`/api/rfqs/${r.id}/quote`,input('Quote amount (SGD)','amount','number',q?.amount??r.budget,'min="1" required')+area('Notes','notes',q?.notes||''),q?'Update quotation':'Submit quotation','compact')}</article>`}).join('')||empty('No requests available yet.'));}
if(page==='Users')return adminUsers();
if(page==='Audit log')return panel('System audit trail',`<div class="notice">Hash chain: ${w.audit.chain_verified?'valid':'integrity check failed'} · ${w.audit.total_entries} records. A hash chain is tamper-evident, not tamper-proof.</div>`+table(['Time','Actor ID','Action','Detail'],w.audit.entries.map(a=>[esc(a.created_at),esc(a.actor_id.slice(0,10)),esc(a.action),esc(a.detail)])));
return empty('Page not found.');}
root.addEventListener('change',e=>{if(page==='Talent pool'&&w?.user.role==='employer'&&['talent-job','talent-sort'].includes(e.target.id)){if(e.target.id==='talent-job')talentJob=e.target.value;else talentSort=e.target.value==='alias'?'alias':'match';updateTalentResults();return;}if(e.target.id==='course-sort'&&page==='Training'&&w?.user.role==='candidate'){courseSort=e.target.value==='latest'?'latest':'earliest';updateTrainingResults();return;}if(e.target.name==='role'&&!w?.authenticated){const org=document.querySelector('#org-field');org.hidden=e.target.value==='candidate';org.querySelector('input').required=!org.hidden;}});
root.addEventListener('input',e=>{if(page==='Talent pool'&&w?.user.role==='employer'&&e.target.id==='talent-search'){talentSearch=e.target.value;updateTalentResults();return;}if(e.target.id==='course-search'&&page==='Training'&&w?.user.role==='candidate'){courseSearch=e.target.value;updateTrainingResults();return;}if(e.target.id==='user-search'){userSearch=e.target.value;document.querySelector('#user-results').innerHTML=adminUserRows();}else if(e.target.id==='job-search'){filter=e.target.value;const matches=w.matches.filter(m=>[m.job.title,m.job.company,m.job.sector,...m.job.required_skills.map(s=>s.name)].join(' ').toLowerCase().includes(filter.toLowerCase()));document.querySelector('#job-results').innerHTML=matches.map(jobCard).join('')||empty('No matching jobs.');}else if(e.target.form)e.target.form.dataset.dirty='1';});
root.addEventListener('submit',async e=>{e.preventDefault();if(busy)return;const f=e.target;if(!f.dataset.path)return;busy=true;const button=f.querySelector('button[type="submit"],button.primary');if(button)button.disabled=true;try{const data=Object.fromEntries(new FormData(f));for(const c of f.querySelectorAll('input[type="checkbox"]'))data[c.name]=c.checked;if(f.id==='auth-form'&&register){if(data.password!==data.confirm_password)throw new Error('Passwords do not match.');delete data.confirm_password;}if(f.dataset.path==='/api/account/password'&&data.new_password!==data.confirm_password)throw new Error('Passwords do not match.');if(f.id==='resume'){const file=data.resume;if(!file||file.size>1000000)throw new Error('Choose a resume under 1 MB.');const bytes=new Uint8Array(await file.arrayBuffer());let binary='';for(let i=0;i<bytes.length;i+=8192)binary+=String.fromCharCode(...bytes.subarray(i,i+8192));delete data.resume;data.filename=file.name;data.content_base64=btoa(binary);}const result=await api(f.dataset.path,data);if(f.dataset.path==='/api/auth/register'){register=false;render();message(result.message);return;}if(f.dataset.path==='/api/auth/login'){page='Overview';await load();connect();message('Welcome back.');return;}if(/^\/api\/jobs\/\d+\/edit$/.test(f.dataset.path))editingJob=null;if(/^\/api\/courses\/\d+\/edit$/.test(f.dataset.path))editingCourse=null;if(/^\/api\/admin\/users\/[a-f0-9]+\/profile$/.test(f.dataset.path))editingUser=null;await load();message(result.scan?`${result.scan.extracted_skills.length} skills found; ${result.scan.pii_redacted_count} personal identifiers masked.`:(result.message||'Saved successfully.'));}catch(err){message(err.message,true);}finally{busy=false;if(button)button.disabled=false;}});
root.addEventListener('invalid',e=>{if(e.target.matches('.markdown-editor textarea'))showMarkdownPreview(e.target.closest('.markdown-editor'),false);},true);
root.addEventListener('click',e=>{const b=e.target.closest('[data-md-action]');if(b&&!busy)editMarkdown(b.closest('.markdown-editor'),b.dataset.mdAction);});
root.addEventListener('click',async e=>{const b=e.target.closest('[data-action]');if(!b||busy)return;const a=b.dataset.action,id=b.dataset.id;if(a==='toggle-auth'){register=!register;render();return;}if(a==='nav'){if((editingJob||editingCourse||editingUser||page==='My courses')&&root.querySelector('form[data-dirty="1"]')&&!confirm('Discard unsaved changes?'))return;editingJob=null;editingCourse=null;editingUser=null;page=id;filter='';render();window.scrollTo(0,0);return;}if(a==='theme'){if(page==='My courses'&&root.querySelector('form[data-dirty="1"]')&&!confirm('Discard unsaved changes?'))return;dark=!dark;localStorage.setItem('sp-theme',dark?'dark':'light');theme();render();return;}if(a==='edit-user'||a==='cancel-user-edit'){if(root.querySelector('form[data-dirty="1"]')&&!confirm('Discard unsaved changes?'))return;editingUser=a==='edit-user'?id:null;render();document.querySelector('#user-editor')?.scrollIntoView({block:'start'});return;}if(a==='edit-job'||a==='cancel-job-edit'){if(root.querySelector('form[data-dirty="1"]')&&!confirm('Discard unsaved changes?'))return;editingJob=a==='edit-job'?Number(id):null;render();document.querySelector('#job-editor')?.scrollIntoView({block:'start'});return;}if(a==='edit-course'||a==='cancel-course-edit'){if(root.querySelector('form[data-dirty="1"]')&&!confirm('Discard unsaved changes?'))return;editingCourse=a==='edit-course'?Number(id):null;render();document.querySelector('#course-editor')?.scrollIntoView({block:'start'});return;}busy=true;b.disabled=true;try{if(a==='logout'){await api('/api/auth/logout',{});if(stream)stream.close();stream=null;register=false;page='Overview';await load();return;}if(a==='refresh'){if(page==='My courses'&&root.querySelector('form[data-dirty="1"]')&&!confirm('Discard unsaved changes?'))return;await load();return;}if(a==='close-job'||a==='reopen-job'){if(root.querySelector('form[data-dirty="1"]'))throw new Error('Save or cancel your draft first.');if(!confirm(a==='close-job'?'Close this job? Existing applications are retained.':'Reopen this job for new applications?'))return;await api(`/api/jobs/${id}/status`,{status:a==='close-job'?'closed':'active'});}else if(a==='close-course'||a==='reopen-course'){if(root.querySelector('form[data-dirty="1"]'))throw new Error('Save or cancel your draft first.');if(!confirm(a==='close-course'?'Close this course? Existing bookings are retained.':'Reopen this course for new bookings?'))return;await api(`/api/courses/${id}/status`,{status:a==='close-course'?'closed':'active'});editingCourse=null;}else if(a==='invite-talent'){const [job,key]=id.split(':');if(!confirm('Send an invitation to apply for this job? The candidate can choose whether to apply.'))return;await api('/api/talent/invite',{job_id:Number(job),talent_key:key});}else if(a==='accept-invitation'){if(!confirm('Accept this invitation and share your name, email and match score with the employer by submitting an application? Your optional shared profile settings also apply.'))return;await api(`/api/talent/invitations/${id}/apply`,{consent:true});}else if(a==='decline-invitation'){if(!confirm('Decline this recruitment invitation?'))return;await api(`/api/talent/invitations/${id}/decline`,{});}else if(a==='apply'){if(!confirm('Share your name, email and match score with this employer to submit your application? If enabled in Profile, your professional profile is also shared.'))return;await api('/api/apply',{job_id:Number(id),consent:true});}else if(a==='book'){if(!confirm('Share your name and email with this training provider to request a seat? If enabled in Profile, your professional profile is also shared. The fee is an estimate only.'))return;await api('/api/book',{course_id:Number(id),consent:true});}else if(a==='delete-alert'){await api(`/api/alerts/${id}/delete`,{});}else if(a==='read'){await api('/api/notifications/read',{});}await load();message('Done.');}catch(err){message(err.message,true);}finally{busy=false;b.disabled=false;}});
load().then(()=>{if(w.authenticated)connect();}).catch(e=>{root.innerHTML='<main class="loading">Unable to connect. Reload the page to retry.</main>';message(e.message,true);});
