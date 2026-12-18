/*CLOUD-START*/
// ---------- team sign-in and sync (Supabase) ----------
// Public project settings. The key below is the public "anon" key: safe to publish, because every table is locked by row-level security.
const CLOUD={url:'https://sgptrjinovouinbvzfmw.supabase.co',key:'sb_publishable_6Ta4yqxWmIXWQ0YPJFuBdw_DBG74n26'};
const cloud={client:null,session:null,venue:null,venueName:'',member:null,role:null,version:0,dirty:false,pushing:false,timer:null,lastSync:null,members:[],requests:[],myRequests:[],rotas:[],staffWeek:null,ready:false};
const cloudOn=()=>!!(CLOUD.url&&CLOUD.key);
const isMgr=()=>cloud.role==='owner'||cloud.role==='manager';
// an invite link (?join=CODE): read the code, then take it out of the address bar straight away
const joinCode=(()=>{const q=new URLSearchParams(location.search),c=q.get('join');if(c){q.delete('join');const qs=q.toString();try{history.replaceState(null,'',location.pathname+(qs?'?'+qs:'')+location.hash)}catch(e){}}return c})();
// invite codes are hex; show them in groups of 4, accept them with or without spaces or dashes
const normCode=c=>String(c||'').replace(/[^0-9a-z]/gi,'').toUpperCase();
const groupCode=c=>normCode(c).replace(/(.{4})(?=.)/g,'$1 ');
const BADCODE='That invite code isn\'t valid or has run out. Ask your manager for a new one.';
function loadLib(){return new Promise((res,rej)=>{if(window.supabase)return res();const s=document.createElement('script');s.src='vendor/supabase-2.120.1.js';s.onload=res;s.onerror=()=>rej(new Error('Could not load the sign-in library'));document.head.appendChild(s)})}
const cErr=e=>{const m=(e&&(e.message||e.error_description))||String(e||'Something went wrong');
  if(/Invalid login credentials/i.test(m))return'That email and password don\'t match. Check them, or use "Forgot password".';
  if(/already registered|already been registered/i.test(m))return'That email already has a login. Use Sign in instead.';
  if(/Password should be/i.test(m))return'The password needs to be at least 8 characters.';
  if(/code is not valid|has expired/i.test(m))return BADCODE;
  if(/too many/i.test(m))return'Too many wrong invite codes. Wait an hour, then try again with the code your manager sent.';
  if(/Failed to fetch|NetworkError/i.test(m))return'No internet connection. Your changes are saved on this device and will sync when you\'re back online.';
  return m};

// --- styles for the new parts
document.head.insertAdjacentHTML('beforeend',`<style>
.syncPill{display:inline-flex;align-items:center;gap:6px;font-size:12px;font-weight:600;border:1px solid var(--line);border-radius:999px;padding:3px 10px;background:var(--card);color:var(--muted)}
.syncPill i{width:8px;height:8px;border-radius:50%;background:var(--muted)}.syncPill.ok i{background:var(--walk)}.syncPill.busy i{background:#f59f00}.syncPill.err i{background:var(--warn)}
.reqCard{border:1px solid var(--line);border-radius:12px;padding:10px 12px;margin:8px 0;font-size:14px}.reqCard .btns{margin-top:8px}
.reqTag{display:inline-block;font-size:11.5px;font-weight:700;border-radius:999px;padding:1px 8px;border:1px solid var(--line);color:var(--muted)}
.reqTag.pending{border-color:#f59f00;color:#b26b00}.reqTag.approved{border-color:var(--walk);color:var(--walk)}.reqTag.declined,.reqTag.cancelled{color:var(--muted)}
.myDay{display:flex;justify-content:space-between;gap:10px;padding:10px 0;border-bottom:1px solid var(--line)}.myDay:last-child{border-bottom:none}
.myDay.mine{background:color-mix(in srgb,var(--accent) 8%,transparent);margin:0 -12px;padding:10px 12px;border-radius:10px}
.myDay .who{font-size:13px;color:var(--muted)}.myShift{font-weight:700}
.authTabs{display:flex;gap:6px;margin:10px 0}.authTabs button{flex:1}
.codeBox{font:700 26px/1.2 ui-monospace,Menlo,monospace;letter-spacing:4px;text-align:center;padding:12px;border:2px dashed var(--line);border-radius:12px;margin:10px 0}
</style>`);

// --- page parts
$('setup').insertAdjacentHTML('afterbegin',`<div class="card hide" id="cloudCard"></div><div class="card hide" id="accessCard"></div>`);
document.querySelector('#rota').insertAdjacentHTML('afterbegin',`<div class="card hide" id="reqCardMgr"></div>`);
document.querySelector('main').insertAdjacentHTML('beforeend',`<section id="mine" class="hide"><div class="card" id="mineHead"></div><div class="card" id="mineRota"></div><div class="card" id="mineReqs"></div></section>`);
$('tabs').insertAdjacentHTML('afterbegin',`<button data-t="mine" class="hide" id="mineTab"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="8" r="4"/><path d="M4 21c0-4 4-6 8-6s8 2 8 6"/></svg><span>My rota</span></button>`);
const _showTab=showTab;showTab=function(t){_showTab(t);if(t==='mine')renderMine();if(t==='setup'){renderCloudCard();renderAccess()}};
$('tabs').onclick=e=>{const b=e.target.closest('[data-t]');if(b)showTab(b.dataset.t)};

// --- status pill in the header
{const vl=$('venueLabel');if(vl)vl.insertAdjacentHTML('afterend',' <span class="syncPill hide" id="syncPill"><i></i><span>Offline</span></span>')}
function pill(state,text){const p=$('syncPill');if(!p)return;p.classList.remove('hide','ok','busy','err');if(state)p.classList.add(state);p.querySelector('span').textContent=text}

// --- sign in / create login
function openAuth(mode){mode=mode||(joinCode?'create':'signin');
  $('modalHost').innerHTML=`<div class="modalBack top" id="mb"><div class="modal"><h3>${joinCode?'Join your team on Floor Call':'Team sign-in'}</h3>
    <div class="authTabs"><button class="btn ${mode==='signin'?'':'ghost'} sm" id="aSignin">Sign in</button><button class="btn ${mode==='create'?'':'ghost'} sm" id="aCreate">Create login</button></div>
    ${mode==='create'?`<label class="f" for="aCode">Invite code from your manager</label><input id="aCode" value="${esc(groupCode(joinCode||''))}" placeholder="Leave blank if you're setting up a new venue" autocapitalize="characters">
      <div id="aNewVenue" class="${joinCode?'hide':''}"><label class="f" for="aVenue">Venue name (new venues only)</label><input id="aVenue" value="${esc(db.settings.venue||'')}"></div>`:''}
    <div id="aSocial" class="socialBox hide"></div>
    <label class="f" for="aEmail">Email</label><input id="aEmail" type="email" autocomplete="email" inputmode="email">
    <label class="f" for="aPass">Password</label><input id="aPass" type="password" autocomplete="${mode==='create'?'new-password':'current-password'}" placeholder="${mode==='create'?'At least 8 characters':''}">
    <p class="note" id="aMsg" style="min-height:1em"></p>
    <div class="btns" style="margin-top:6px"><button class="btn" id="aGo">${mode==='create'?'Create login':'Sign in'}</button><button class="btn ghost" id="mCancel">Not now</button>${mode==='signin'?'<button class="btn ghost sm" id="aForgot" style="margin-left:auto">Forgot password</button>':''}</div>
    <p class="note" style="margin-top:10px">Your login is only for Floor Call. Managers see the full rota and staff details; staff see the published rota and their own requests.</p>
    ${mode==='create'?`<p class="note ${joinCode?'hide':''}" id="aAgree" style="margin-top:6px">By creating a venue you agree to the <a href="terms.html" target="_blank" rel="noopener">terms</a> and <a href="privacy.html" target="_blank" rel="noopener">privacy notice</a>, and confirm you're setting it up for a business.</p><p class="note ${joinCode?'':'hide'}" id="aJoinNote" style="margin-top:6px">Joining with an invite: you use Floor Call under your venue's agreement. <a href="privacy.html" target="_blank" rel="noopener">Privacy notice</a></p>`:'<p class="note" style="margin-top:6px"><a href="terms.html" target="_blank" rel="noopener">Terms</a> · <a href="privacy.html" target="_blank" rel="noopener">Privacy notice</a></p>'}</div></div>`;
  $('aSignin').onclick=()=>openAuth('signin');$('aCreate').onclick=()=>openAuth('create');$('mCancel').onclick=closeModal;
  if($('aCode'))$('aCode').oninput=e=>{const j=!!e.target.value.trim();$('aNewVenue').classList.toggle('hide',j);$('aAgree').classList.toggle('hide',j);$('aJoinNote').classList.toggle('hide',!j)};
  if($('aForgot'))$('aForgot').onclick=async()=>{const em=$('aEmail').value.trim();if(!em){$('aMsg').textContent='Type your email first.';return}
    const{error}=await cloud.client.auth.resetPasswordForEmail(em,{redirectTo:location.origin+location.pathname});$('aMsg').textContent=error?cErr(error):'If that email has a login, a reset link is on its way. If nothing arrives, ask your manager.'};
  $('aGo').onclick=async()=>{const em=$('aEmail').value.trim(),pw=$('aPass').value;const msg=t=>$('aMsg').textContent=t;
    if(!em||!pw){msg('Type your email and password.');return}$('aGo').disabled=true;msg('One moment…');
    try{if(mode==='create'){const code=normCode($('aCode').value);
        const{data,error}=await cloud.client.auth.signUp({email:em,password:pw});if(error)throw error;
        if(!data.session){const r=await cloud.client.auth.signInWithPassword({email:em,password:pw});if(r.error)throw new Error('Your login was made, but email confirmation is switched on. Ask your manager to turn it off in Supabase, or confirm from your email.')}
        cloud.session=(await cloud.client.auth.getSession()).data.session;
        if(code){const r=await cloud.client.rpc('claim_invite',{p_code:code});if(r.error)throw r.error;if(!r.data)throw new Error(BADCODE)}
        else{const r=await cloud.client.rpc('create_venue',{p_name:$('aVenue').value.trim()||db.settings.venue||'My venue',p_display:db.settings.me||''});if(r.error)throw r.error}
      }else{const{error}=await cloud.client.auth.signInWithPassword({email:em,password:pw});if(error)throw error}
      closeModal();await afterSignIn(true);
    }catch(e){msg(cErr(e));$('aGo').disabled=false}};
  renderSocial(mode);
  setTimeout(()=>{const el=$(mode==='create'?'aCode':'aEmail');if(el&&!(mode==='create'&&joinCode))el.focus()},50)}

// --- one-tap sign-in (Google, Microsoft, Apple, Facebook): a button shows only once that provider is switched on in Supabase
const SOCIAL=[['google','Google'],['azure','Microsoft'],['apple','Apple'],['facebook','Facebook']];
async function socialOn(){if(cloud.providers)return cloud.providers;
  try{const ctl=new AbortController();setTimeout(()=>ctl.abort(),4000);
    const r=await fetch(CLOUD.url+'/auth/v1/settings',{headers:{apikey:CLOUD.key},signal:ctl.signal});const j=await r.json();
    cloud.providers=SOCIAL.filter(([k])=>j.external&&j.external[k]);}catch(e){cloud.providers=[]}
  return cloud.providers}
async function renderSocial(mode){const box=$('aSocial');if(!box)return;const list=await socialOn();if(!list.length||!$('aSocial'))return;
  box.innerHTML=list.map(([k,n])=>`<button class="btn ghost socialBtn" data-prov="${k}">Continue with ${n}</button>`).join('')+'<p class="orLine"><span>or use your email</span></p>';
  box.classList.remove('hide');
  box.querySelectorAll('[data-prov]').forEach(b=>b.onclick=async()=>{
    const code=normCode($('aCode')&&$('aCode').value);
    const pend={mode,code,venue:($('aVenue')&&$('aVenue').value.trim())||db.settings.venue||'',me:db.settings.me||'',at:Date.now()};
    try{sessionStorage.setItem('fc-oauth',JSON.stringify(pend))}catch(e){}
    b.disabled=true;$('aMsg').textContent='Opening '+b.textContent.replace('Continue with ','')+'…';
    const opt={redirectTo:location.origin+location.pathname};if(b.dataset.prov==='azure')opt.scopes='email';
    const{error}=await cloud.client.auth.signInWithOAuth({provider:b.dataset.prov,options:opt});
    if(error){$('aMsg').textContent=cErr(error);b.disabled=false}})}
// after coming back from Google or Microsoft: finish joining with the invite code, or set up the new venue
async function finishSocial(){let p=null;try{p=JSON.parse(sessionStorage.getItem('fc-oauth')||'null');sessionStorage.removeItem('fc-oauth')}catch(e){}
  if(!p||Date.now()-(p.at||0)>30*60*1000)return false;
  try{if(p.code){const r=await cloud.client.rpc('claim_invite',{p_code:normCode(p.code)});if(r.error&&!/already in this venue/.test(r.error.message||''))throw r.error;if(!r.error&&!r.data)throw new Error(BADCODE)}
    else if(p.mode==='create'){const{data:mem}=await cloud.client.from('members').select('id').eq('user_id',cloud.session.user.id).limit(1);
      if(!mem||!mem.length){const r=await cloud.client.rpc('create_venue',{p_name:p.venue||'My venue',p_display:p.me||''});if(r.error)throw r.error}}
  }catch(e){longToast(cErr(e))}
  return true}

// sign out, and (ticked by default) remove the venue's data from this device too
function cloudSignOut(){$('modalHost').innerHTML=`<div class="modalBack" id="mb"><div class="modal"><h3>Sign out?</h3>
    <label style="display:flex;gap:8px;align-items:flex-start;font-size:14px;margin-top:10px"><input type="checkbox" id="soWipe" checked style="width:auto;margin-top:3px"> <span><b>Also remove this venue's data from this device</b><br><span class="note">Leave this ticked on a shared or work device. ${isMgr()?'The team copy stays online, and comes back when you sign in again.':'Your rota and requests come back when you sign in again.'}</span></span></label>
    <p class="note" id="soMsg"></p><div class="btns" style="margin-top:12px"><button class="btn" id="soGo">Sign out</button><button class="btn ghost" id="mCancel">Cancel</button></div></div></div>`;
  $('mCancel').onclick=closeModal;$('soGo').onclick=async()=>{const wipe=$('soWipe').checked;$('soGo').disabled=true;
    if(cloud.dirty)await pushNow();
    if(wipe&&isMgr()&&cloud.dirty){$('soMsg').textContent='Some changes haven\'t reached the team copy yet. Connect to the internet and try again, or untick the box to keep them on this device.';$('soGo').disabled=false;return}
    closeModal();await doSignOut(wipe)}}
async function doSignOut(wipe){clearInterval(cloud.poll);try{await cloud.client.auth.signOut()}catch(e){}
  if(wipe){['shiftdesk-v2','shiftdesk-v1','fc-kiosk','fc-kiosk-lock','shiftdesk-auth'].forEach(k=>{try{localStorage.removeItem(k)}catch(e){}});try{sessionStorage.removeItem('fc-oauth')}catch(e){}
    location.replace(location.pathname);return}
  Object.assign(cloud,{session:null,venue:null,member:null,role:null,version:0,dirty:false,members:[],requests:[],myRequests:[]});
  setStaffMode(false);pill(null,'Not signed in');renderCloudCard();renderAccess();renderMgrRequests();toast('Signed out')}

// --- what happens after signing in
async function afterSignIn(fresh){
  const{data:{session}}=await cloud.client.auth.getSession();cloud.session=session;if(!session){pill(null,'Not signed in');renderCloudCard();return}
  const{data:mem,error}=await cloud.client.from('members').select('id,venue_id,role,staff_key,display_name,venues(name)').eq('user_id',session.user.id).order('created_at');
  if(error){pill('err','Sync error');toast(cErr(error));return}
  if(!mem||!mem.length){pill('err','No venue');renderCloudCard();if(fresh)longToast('Signed in, but this login isn\'t linked to a venue yet. Ask your manager for an invite code, or set up a new venue under Create login.');return}
  const m=mem.find(x=>x.role!=='staff')||mem[0];cloud.member=m;cloud.venue=m.venue_id;cloud.role=m.role;cloud.venueName=m.venues?.name||'';
  if(isMgr()){setStaffMode(false);await pullState(fresh);await loadMembers();await loadRequests();startPolling()}
  else{setStaffMode(true);await loadMine();startPolling()}
  renderCloudCard();renderAccess();cloud.ready=true}

// --- managers: sync the full copy
const stripForCloud=d=>{const c=JSON.parse(JSON.stringify(d));if(c.settings){delete c.settings.pin;delete c.settings.theme}delete c.lastBackup;delete c.backupSnooze;return c};
const hasRealData=d=>(d.staff||[]).some(p=>!p.example)||(d.stock||[]).length||Object.keys(d.nights||{}).length;
async function pullState(fresh){pill('busy','Syncing…');
  const{data,error}=await cloud.client.from('venue_state').select('data,version,updated_at').eq('venue_id',cloud.venue).maybeSingle();
  if(error){pill('err','Sync error');toast(cErr(error));return}
  const remote=data?.data||{},rv=data?.version||0,remoteHas=hasRealData(remote);
  if(!remoteHas&&rv===0){ // empty team copy
    if(hasRealData(db)){if(fresh)confirmUpload();else{cloud.version=0;pill('busy','Not uploaded yet')}}else{cloud.version=0;cloud.dirty=true;schedulePush()}
    return}
  if(fresh&&hasRealData(db)&&JSON.stringify(stripForCloud(db))!==JSON.stringify(remote)&&cloud.version!==rv&&!db.cloudVenue){
    $('modalHost').innerHTML=`<div class="modalBack" id="mb"><div class="modal"><h3>Use the team copy?</h3><p class="note">Your venue already has a rota saved online${data.updated_at?' (last changed '+esc(new Date(data.updated_at).toLocaleString(loc(),{weekday:'short',day:'numeric',month:'short',hour:'2-digit',minute:'2-digit'}))+')':''}. This device has its own copy too. Which one should everyone use?</p>
      <div class="btns" style="margin-top:12px"><button class="btn" id="cTeam">Use the team copy</button><button class="btn ghost" id="cMine">Replace it with this device's copy</button></div><p class="note" style="margin-top:8px">Tip: download a backup from Settings first if you're unsure.</p></div></div>`;
    $('cTeam').onclick=()=>{closeModal();applyRemote(remote,rv)};$('cMine').onclick=()=>{closeModal();cloud.version=rv;cloud.dirty=true;pushNow()};return}
  applyRemote(remote,rv)}
function applyRemote(remote,rv){remote=sanitizeDb(JSON.parse(JSON.stringify(isObj(remote)?remote:{})));const keep={pin:db.settings?.pin,theme:db.settings?.theme,lastBackup:db.lastBackup,backupSnooze:db.backupSnooze};
  db=Object.assign({settings:{},staff:[],templates:[],shifts:[],nights:{}},remote);db.settings=Object.assign({},db.settings,{pin:keep.pin,theme:keep.theme});db.lastBackup=keep.lastBackup;db.backupSnooze=keep.backupSnooze;db.cloudVenue=cloud.venue;
  cloud.version=rv;cloud.dirty=false;cloud.lastSync=new Date();localSave();try{refreshAll();renderBackupTip&&renderBackupTip()}catch(e){}synced();migratePins()}
function confirmUpload(){$('modalHost').innerHTML=`<div class="modalBack" id="mb"><div class="modal"><h3>Put this rota online?</h3><p class="note">Your new team account is empty. Upload the rota, team, stock and reports from this device so other managers can see them, and staff can see the rota you publish?</p>
  <p class="note">Only managers can see contact details, pay rates and notes. Staff only see first names and shift times on rotas you publish.</p>
  <div class="btns" style="margin-top:12px"><button class="btn" id="cUp">Upload</button><button class="btn ghost" id="mCancel">Not yet</button></div></div></div>`;
  $('cUp').onclick=()=>{closeModal();db.cloudVenue=cloud.venue;cloud.version=0;cloud.dirty=true;pushNow()};$('mCancel').onclick=()=>{closeModal();pill('busy','Not uploaded yet')}}
function synced(){cloud.lastSync=new Date();pill('ok','Synced '+cloud.lastSync.toLocaleTimeString(loc(),{hour:'2-digit',minute:'2-digit'}));const s=$('cSyncTxt');if(s)s.textContent='Last synced '+cloud.lastSync.toLocaleTimeString(loc(),{hour:'2-digit',minute:'2-digit'})}
function schedulePush(){if(!cloud.session||!isMgr()||!db.cloudVenue)return;clearTimeout(cloud.timer);pill('busy','Saving…');cloud.timer=setTimeout(pushNow,1500)}
async function pushNow(){if(!cloud.session||!isMgr()||cloud.pushing)return;clearTimeout(cloud.timer);cloud.pushing=true;
  try{const{data,error}=await cloud.client.rpc('save_state',{p_venue:cloud.venue,p_data:stripForCloud(db),p_base:cloud.version});
    if(error)throw error;
    if(data===-1){cloud.pushing=false;return conflict()}
    cloud.version=data;cloud.dirty=false;synced();db.cloudVenue=cloud.venue;localSave()}
  catch(e){pill('err','Not synced');if(!navigator.onLine)pill('err','Offline, will retry')}
  finally{cloud.pushing=false}}
async function conflict(){const{data}=await cloud.client.from('venue_state').select('data,version,updated_at').eq('venue_id',cloud.venue).maybeSingle();if(!data)return;
  $('modalHost').innerHTML=`<div class="modalBack" id="mb"><div class="modal"><h3>Someone else saved changes</h3><p class="note">Another manager changed the rota at ${esc(new Date(data.updated_at).toLocaleTimeString(loc(),{hour:'2-digit',minute:'2-digit'}))}, while you were making changes here.</p>
    <div class="btns" style="margin-top:12px"><button class="btn" id="cTheirs">Load their changes</button><button class="btn ghost" id="cOurs">Keep mine instead</button></div><p class="note" style="margin-top:8px">"Load their changes" drops your last few changes. "Keep mine" replaces theirs.</p></div></div>`;
  $('cTheirs').onclick=()=>{closeModal();applyRemote(data.data,data.version);toast('Loaded the latest team copy')};$('cOurs').onclick=()=>{closeModal();cloud.version=data.version;cloud.dirty=true;pushNow()}}
async function pollOnce(){if(!cloud.session||document.hidden)return;
  if(isMgr()){if(cloud.dirty||cloud.pushing||!db.cloudVenue)return;const{data}=await cloud.client.from('venue_state').select('version').eq('venue_id',cloud.venue).maybeSingle();
    if(data&&data.version>cloud.version){const r=await cloud.client.from('venue_state').select('data,version').eq('venue_id',cloud.venue).maybeSingle();if(r.data&&!cloud.dirty){applyRemote(r.data.data,r.data.version);toast('Updated with changes from another device')}}
    await loadRequests()}
  else await loadMine(true)}
function startPolling(){clearInterval(cloud.poll);cloud.poll=setInterval(pollOnce,30000)}
document.addEventListener('visibilitychange',()=>{if(!document.hidden)pollOnce()});
window.addEventListener('online',()=>{if(cloud.dirty)pushNow()});

// hook saves: every local save also syncs (managers only)
const localSave=save;save=function(){localSave();if(cloud.session&&isMgr()&&db.cloudVenue){cloud.dirty=true;schedulePush()}};

// --- publishing: also send the staff view of the week
const _publishWeek=publishWeek;publishWeek=function(){_publishWeek();publishPublic(week)};
async function publishPublic(w){if(!cloud.session||!isMgr())return;const days=weekDays(w);
  const people=db.staff.filter(p=>!p.example).map(p=>({key:p.id,name:(p.name||'').split(' ')[0],role:p.role||'',
    shifts:days.flatMap(d=>shiftsOn(p.id,d).filter(s=>!s.sick&&s.start).map(s=>({d,start:s.start,end:s.end,t:(tplById(s.tpl)||{}).name||''})))})).filter(x=>x.shifts.length);
  // (booked-off days, reasons and sick days are never sent: staff only see who is working when)
  const{error}=await cloud.client.from('rota_public').upsert({venue_id:cloud.venue,week:w,data:{venue:db.settings.venue||cloud.venueName,people},published_at:new Date().toISOString()});
  if(error)toast('Published here, but staff can\'t see it yet: '+cErr(error));else toast('Published. Staff with a login can see this week now.')}

// --- managers: team access
// (invite codes are never read back from the database: make_invite returns the code once, when it's made)
const MEMBER_COLS='id,role,staff_key,display_name,user_id,invite_expires,created_at';
async function loadMembers(){if(!isMgr())return;const{data}=await cloud.client.from('members').select(MEMBER_COLS).eq('venue_id',cloud.venue).order('created_at');cloud.members=data||[]}
function memberFor(staffId){return cloud.members.find(m=>m.staff_key===staffId)}
// removing a person from the team also removes their app login (staff can't keep seeing the rota after they leave)
const _removePerson=removePerson;removePerson=function(id){const p=staffById(id),ms=cloud.session&&isMgr()?cloud.members.filter(m=>m.staff_key===id&&m.role!=='owner'):[];
  _removePerson(id);if(p&&ms.length)cloudForget(ms,p.name)};
async function cloudForget(ms,name){let bad=0;for(const m of ms){const r=await cloud.client.from('members').delete().eq('id',m.id);if(r.error)bad++}
  await loadMembers();renderAccess();
  if(bad)longToast(`${name} was removed here, but their app login couldn't be switched off. Remove it under Settings, Team access.`);
  else toast(`${name} removed, and their app login switched off`,true)}
async function inviteStaff(staffId,role){const p=staffById(staffId);if(!p)return;role=role||'staff';
  let m=memberFor(staffId);
  if(!m){const r=await cloud.client.from('members').insert({venue_id:cloud.venue,role,staff_key:p.id,display_name:(p.name||'').split(' ')[0]}).select(MEMBER_COLS).single();if(r.error){toast(cErr(r.error));return}m=r.data}
  else if(m.role!==role&&!m.user_id){const r=await cloud.client.from('members').update({role}).eq('id',m.id);if(r.error){toast(cErr(r.error));return}}
  const{data:code,error}=await cloud.client.rpc('make_invite',{p_member:m.id});if(error){toast(cErr(error));return}
  await loadMembers();showInvite(p,code,role)}
function showInvite(p,code,role){const link=location.origin+location.pathname+'?join='+normCode(code),first=(p.name||'').split(' ')[0];
  const txt=`Hi ${first}, you can now see the rota on Floor Call${db.settings.venue?' for '+db.settings.venue:''}. Open this link, tap "Create login", and your invite code is filled in: ${link}\nInvite code: ${groupCode(code)} (works once, for 14 days)`;
  $('modalHost').innerHTML=`<div class="modalBack" id="mb"><div class="modal"><h3>Invite ${esc(first)} as ${role==='manager'?'a manager':'staff'}</h3><p class="note">Send ${esc(first)} this code or link. It works once and runs out in 14 days.</p><div class="codeBox">${esc(groupCode(code))}</div>
    <div class="btns">${p.phone?`<a class="btn" href="${esc(waLink(p.phone,txt))}" target="_blank" rel="noopener">Send by WhatsApp</a>`:''}<button class="btn ${p.phone?'ghost':''}" id="iCopy">Copy message</button><button class="btn ghost" id="mCancel">Done</button></div></div></div>`;
  $('iCopy').onclick=()=>copyText(txt,'Invite copied','Invite message');$('mCancel').onclick=()=>{closeModal();renderAccess()}}
function renderAccess(){const c=$('accessCard');if(!c)return;const show=cloudOn()&&cloud.session&&isMgr();c.classList.toggle('hide',!show);if(!show)return;
  const rows=db.staff.filter(p=>!p.example).map(p=>{const m=memberFor(p.id);const st=!m?'<span class="reqTag">No login</span>':m.user_id?`<span class="reqTag approved">${m.role==='staff'?'Staff':'Manager'} · signed up</span>`:`<span class="reqTag pending">Invited${m.invite_expires&&new Date(m.invite_expires)<new Date()?' (expired)':''}</span>`;
    return`<div class="toRow"><span><b>${esc(p.name)}</b> ${st}</span><span class="btns">${!m||!m.user_id?`<button class="btn ghost sm" data-inv="${esc(p.id)}">${m?'New code':'Invite'}</button>`:''}${m&&m.role!=='owner'?`<button class="iconBtn" data-revoke="${esc(m.id)}" title="Remove app access" aria-label="Remove app access for ${esc(p.name)}">✕</button>`:''}</span></div>`}).join('');
  const others=cloud.members.filter(m=>!m.staff_key&&m.role!=='owner'),former=cloud.members.filter(m=>m.staff_key&&m.role!=='owner'&&!staffById(m.staff_key));
  c.innerHTML=`<h2>Team access</h2><p class="sub">Invite people to sign in. Staff see the published rota and can ask for time off, swaps and availability. ${cloud.role==='owner'?'You can also make someone a manager, with full access.':''}</p>
    ${rows||'<p class="note">Add your team in Team &amp; shifts first.</p>'}${others.length?others.map(m=>`<div class="toRow"><span><b>${esc(m.display_name||'Manager')}</b> <span class="reqTag">${esc(m.role)}</span></span><button class="iconBtn" data-revoke="${esc(m.id)}" aria-label="Remove access">✕</button></div>`).join(''):''}
    ${former.length?`<h3 style="font-size:14px;margin:14px 0 4px">Former staff — still has access</h3><p class="note" style="margin:0 0 6px">These logins belong to people who are no longer on your team.</p>${former.map(m=>`<div class="toRow"><span><b>${esc(m.display_name||'Someone')}</b> <span class="reqTag pending">${m.user_id?'Can still sign in':'Invite not used yet'}</span></span><button class="btn ghost sm" data-revoke="${esc(m.id)}">Remove access</button></div>`).join('')}`:''}`;
  c.onclick=async e=>{const t=e.target.closest('[data-inv],[data-revoke]');if(!t)return;
    if(t.dataset.inv){let role='staff';if(cloud.role==='owner'){const p=staffById(t.dataset.inv);$('modalHost').innerHTML=`<div class="modalBack" id="mb"><div class="modal"><h3>Invite ${esc(p.name.split(' ')[0])} as…</h3><div class="btns" style="margin-top:12px"><button class="btn" id="rS">Staff</button><button class="btn ghost" id="rM">Manager (full access)</button><button class="btn ghost" id="mCancel">Cancel</button></div></div></div>`;
        $('mCancel').onclick=closeModal;$('rS').onclick=()=>{closeModal();inviteStaff(t.dataset.inv,'staff')};$('rM').onclick=()=>{closeModal();inviteStaff(t.dataset.inv,'manager')};return}
      inviteStaff(t.dataset.inv,role);return}
    if(t.dataset.revoke){const m=cloud.members.find(x=>x.id===t.dataset.revoke);confirmBox('Remove app access?',`${m?.display_name||'This person'} won't be able to sign in to this venue any more. Their shifts stay on the rota.`,'Remove access',async()=>{const r=await cloud.client.from('members').delete().eq('id',t.dataset.revoke);if(r.error)toast(cErr(r.error));else{await loadMembers();renderAccess();toast('Access removed')}})}}}

// --- settings card
function renderCloudCard(){const c=$('cloudCard');if(!c)return;c.classList.toggle('hide',!cloudOn());if(!cloudOn())return;
  if(!cloud.session){c.innerHTML=`<h2>Team sign-in</h2><p class="sub">Sign in to keep the rota in sync across devices and let staff see the rota on their phones. Without signing in, no venue data is sent to us: it stays on this device.</p><div class="btns"><button class="btn" id="cIn">Sign in</button><button class="btn ghost" id="cNew">Set up a new venue</button></div>`;
    $('cIn').onclick=()=>openAuth('signin');$('cNew').onclick=()=>openAuth('create');return}
  c.innerHTML=`<h2>Team sign-in</h2><p class="sub">Signed in as <b>${esc(cloud.session.user.email)}</b>${cloud.venue?` · ${esc(cloud.venueName||'your venue')} · ${cloud.role==='owner'?'Owner':cloud.role==='manager'?'Manager':'Staff'}`:''}.</p>
    <p class="note">${isMgr()?'Your venue\'s rota, team details, reports and stock are kept on this device and in Floor Call\'s online database (Supabase, EU – Ireland region), so other managers can see them. Staff only get the rotas you publish.':'Your rota and requests are kept in Floor Call\'s online database (Supabase, EU – Ireland region).'} <a href="privacy.html" target="_blank" rel="noopener">Privacy notice</a></p>
    <p class="note" id="cSyncTxt">${cloud.lastSync?'Last synced '+cloud.lastSync.toLocaleTimeString(loc(),{hour:'2-digit',minute:'2-digit'}):''}</p>
    <div class="btns">${isMgr()?'<button class="btn ghost" id="cSync">Sync now</button>':''}<button class="btn ghost" id="cOut">Sign out</button></div>`;
  if($('cSync'))$('cSync').onclick=async()=>{if(cloud.dirty)await pushNow();else await pullState(false)};$('cOut').onclick=cloudSignOut}

// --- requests: managers
const fmtD=x=>parse(x).toLocaleDateString(loc(),{weekday:'short',day:'numeric',month:'short'});
function reqText(r){const p=r.payload||{};
  if(r.kind==='timeoff')return`Time off: ${fmtD(p.from)}${p.to&&p.to!==p.from?' to '+fmtD(p.to):''}${p.why?' · '+esc(p.why):''}`;
  if(r.kind==='swap')return`Swap or cover: ${p.d?fmtD(p.d)+' '+esc(p.start||'')+'–'+esc(p.end||''):''}${p.note?' · '+esc(p.note):''}`;
  if(r.kind==='availability')return`Availability: can't work ${p.days&&p.days.length?esc(p.days.join(', ')):'—'}${p.note?' · '+esc(p.note):''}`;return esc(r.kind)}
async function loadRequests(){if(!isMgr())return;const{data}=await cloud.client.from('requests').select('id,member_id,kind,payload,status,reply,created_at').eq('venue_id',cloud.venue).order('created_at',{ascending:false}).limit(60);cloud.requests=data||[];renderMgrRequests()}
function renderMgrRequests(){const c=$('reqCardMgr');if(!c)return;const pend=(cloud.requests||[]).filter(r=>r.status==='pending');const show=cloud.session&&isMgr()&&pend.length;c.classList.toggle('hide',!show);if(!show)return;
  const nameOf=r=>{const m=cloud.members.find(x=>x.id===r.member_id);const p=m&&staffById(m.staff_key);return p?p.name:(m?.display_name||'Someone')};
  c.innerHTML=`<h2>Requests from staff <span class="reqTag pending">${pend.length}</span></h2>${pend.map(r=>`<div class="reqCard"><b>${esc(nameOf(r))}</b> · ${reqText(r)}<br><small class="note">Sent ${esc(new Date(r.created_at).toLocaleString(loc(),{weekday:'short',day:'numeric',month:'short',hour:'2-digit',minute:'2-digit'}))}</small>
    <div class="btns"><button class="btn sm" data-ok="${esc(r.id)}">Approve</button><button class="btn ghost sm" data-no="${esc(r.id)}">Decline</button></div></div>`).join('')}`;
  c.onclick=async e=>{const id=e.target.dataset.ok||e.target.dataset.no;if(!id)return;const r=cloud.requests.find(x=>x.id===id);if(!r)return;const ok=!!e.target.dataset.ok;
    const reply=ok?'':(prompt('Optional: a short reason for declining','')||'');
    const m=cloud.members.find(x=>x.id===r.member_id),sid=m&&m.staff_key,p=sid&&staffById(sid),pl=r.payload||{};
    if(ok&&p){mark();if(r.kind==='timeoff'){(db.timeOff=db.timeOff||[]).push({id:uid(),staffId:sid,from:pl.from,to:pl.to||pl.from,why:pl.why||'Time off'})}
      if(r.kind==='availability'){p.unavail=pl.days||[];p.notes=((p.notes||'').replace(/\n?Can't work:.*$/m,'')+`\nCan't work: ${(pl.days||[]).join(', ')}${pl.note?' ('+pl.note+')':''}`).trim()}
      save();refreshAll()}
    const u=await cloud.client.from('requests').update({status:ok?'approved':'declined',reply,decided_at:new Date().toISOString(),decided_by:cloud.session.user.id}).eq('id',id);
    if(u.error){toast(cErr(u.error));return}await loadRequests();
    toast(ok?(r.kind==='timeoff'?'Approved and added to the rota as time off':r.kind==='swap'?'Approved. Change the shift on the rota, then republish':'Approved and saved on their profile'):'Declined')}}

// --- staff view
function setStaffMode(on){document.querySelectorAll('#setup>.card').forEach(c=>{if(c.id!=='cloudCard'&&c.id!=='accessCard')c.classList.toggle('hide',on)});if(on&&!db.seenGuide){db.seenGuide=true;localSave()}document.querySelectorAll('#tabs button').forEach(b=>b.classList.toggle('hide',on?!['mine','setup'].includes(b.dataset.t):b.dataset.t==='mine'));
  $('mineTab').classList.toggle('hide',!on);document.body.classList.toggle('staffMode',on);
  ['privTip','backupTip'].forEach(id=>{const el=$(id);if(el&&on)el.classList.add('hide')});
  if(on)showTab('mine')}
async function loadMine(quiet){const[rota,reqs]=await Promise.all([cloud.client.from('rota_public').select('week,data,published_at').eq('venue_id',cloud.venue).gte('week',addDays(monday(today()),-7)).order('week'),
    cloud.client.from('requests').select('id,kind,payload,status,reply,created_at').eq('member_id',cloud.member.id).order('created_at',{ascending:false}).limit(20)]);
  const before=JSON.stringify(cloud.rotas);cloud.rotas=rota.data||[];cloud.myRequests=reqs.data||[];
  if(!cloud.staffWeek||!cloud.rotas.some(r=>r.week===cloud.staffWeek))cloud.staffWeek=(cloud.rotas.find(r=>r.week===monday(today()))||cloud.rotas.find(r=>r.week>=monday(today()))||cloud.rotas[cloud.rotas.length-1]||{}).week||null;
  if(quiet&&before!==JSON.stringify(cloud.rotas))toast('The rota has been updated');renderMine();pill('ok','Up to date')}
function renderMine(){if(!cloud.session||isMgr())return;const me=cloud.member,rotas=cloud.rotas,cur=rotas.find(r=>r.week===cloud.staffWeek);
  $('mineHead').innerHTML=`<h2>Hi ${esc(me.display_name||'there')}</h2><p class="sub">${esc(cloud.venueName)} · This shows the rota your manager has published.</p>
    <div class="btns"><button class="btn" id="mOff">Ask for time off</button><button class="btn ghost" id="mSwap">Swap or give away a shift</button><button class="btn ghost" id="mAvail">Set when I can't work</button></div>`;
  if(!cur){$('mineRota').innerHTML='<h2>Rota</h2><p class="empty">No rota published yet. You\'ll see it here as soon as your manager publishes one.</p>'}
  else{const days=weekDays(cur.week),ix=rotas.indexOf(cur),ppl=cur.data.people||[],mine=ppl.find(x=>x.key===me.staff_key);
    let myHrs=0;(mine?.shifts||[]).forEach(s=>myHrs+=hrs(s.start,s.end));
    $('mineRota').innerHTML=`<div class="btns" style="justify-content:space-between;align-items:center"><span class="btns"><button class="btn ghost sm" id="wPrev" ${ix<=0?'disabled':''} aria-label="Previous week">‹</button><h2 style="margin:0">Week of ${esc(parse(cur.week).toLocaleDateString(loc(),{day:'numeric',month:'long'}))}</h2><button class="btn ghost sm" id="wNext" ${ix>=rotas.length-1?'disabled':''} aria-label="Next week">›</button></span><span class="note">${mine?`You: ${(mine.shifts||[]).length} shift${(mine.shifts||[]).length===1?'':'s'}, about ${fmt(myHrs)} hours`:'You\'re not on this week'}</span></div>
      ${days.map(d=>{const my=(mine?.shifts||[]).filter(s=>s.d===d),off=mine&&(mine.off||[]).includes(d),others=ppl.filter(x=>x!==mine&&x.shifts.some(s=>s.d===d));
        return`<div class="myDay ${my.length?'mine':''}"><div><b>${esc(short(d))}</b>${d===today()?' <span class="reqTag pending">Today</span>':''}<div class="who">${others.length?'Also on: '+others.map(x=>esc(x.name)+' '+x.shifts.filter(s=>s.d===d).map(s=>esc(s.start)+'–'+esc(s.end)).join(', ')).join(' · '):''}</div></div>
          <div style="text-align:right">${my.length?my.map(s=>`<div class="myShift">${esc(s.start)}–${esc(s.end)}</div><small class="note">${esc(s.t||'')}</small>`).join(''):off?'<span class="note">Off (booked)</span>':'<span class="note">Off</span>'}</div></div>`}).join('')}
      <p class="note" style="margin-top:8px">Published ${esc(new Date(cur.published_at).toLocaleString(loc(),{weekday:'short',day:'numeric',month:'short',hour:'2-digit',minute:'2-digit'}))}</p>`;
    $('wPrev').onclick=()=>{cloud.staffWeek=rotas[ix-1].week;renderMine()};$('wNext').onclick=()=>{cloud.staffWeek=rotas[ix+1].week;renderMine()}}
  const R=cloud.myRequests;
  $('mineReqs').innerHTML=`<h2>My requests</h2>${R.length?R.map(r=>`<div class="reqCard">${reqText(r)} <span class="reqTag ${esc(r.status)}">${r.status==='pending'?'Waiting':r.status[0].toUpperCase()+r.status.slice(1)}</span>${r.reply?`<br><small class="note">Manager: ${esc(r.reply)}</small>`:''}${r.status==='pending'?`<div class="btns"><button class="btn ghost sm" data-cancel="${esc(r.id)}">Cancel</button></div>`:''}</div>`).join(''):'<p class="empty">No requests yet.</p>'}
    <div class="btns" style="margin-top:10px"><button class="btn ghost sm" id="mOut">Sign out</button></div>`;
  $('mineReqs').onclick=async e=>{const id=e.target.dataset.cancel;if(id){const r=await cloud.client.from('requests').update({status:'cancelled'}).eq('id',id);if(r.error)toast(cErr(r.error));else{toast('Request cancelled');loadMine()}}};
  $('mOut').onclick=cloudSignOut;$('mOff').onclick=()=>staffRequest('timeoff');$('mSwap').onclick=()=>staffRequest('swap');$('mAvail').onclick=()=>staffRequest('availability')}
function staffRequest(kind){const me=cloud.member;let body='';
  if(kind==='timeoff')body=`<div class="row"><div><label class="f" for="qFrom">From</label><input type="date" id="qFrom" min="${today()}"></div><div><label class="f" for="qTo">To</label><input type="date" id="qTo" min="${today()}"></div></div><label class="f" for="qWhy">Reason</label><select id="qWhy"><option>Holiday</option><option>Appointment</option><option>Unavailable</option><option>Other</option></select>`;
  if(kind==='swap'){const mine=[];cloud.rotas.forEach(r=>(r.data.people||[]).filter(x=>x.key===me.staff_key).forEach(x=>x.shifts.forEach(s=>{if(s.d>=today())mine.push(s)})));
    if(!mine.length){toast('You have no upcoming shifts on a published rota');return}
    body=`<label class="f" for="qShift">Which shift?</label><select id="qShift">${mine.map((s,i)=>`<option value="${i}">${esc(fmtD(s.d))} ${esc(s.start)}–${esc(s.end)}</option>`).join('')}</select><label class="f" for="qNote">Note (who could cover, or what you'd swap for)</label><input id="qNote" placeholder="e.g. Sam said he can take it">`;staffRequest.mine=mine}
  if(kind==='availability')body=`<p class="note">Tick the days you can't usually work. Your manager sees this when building the rota.</p><div class="btns" id="qDays">${['Mon','Tue','Wed','Thu','Fri','Sat','Sun'].map(d=>`<label class="btn ghost sm" style="gap:6px"><input type="checkbox" value="${d}" style="width:auto"> ${d}</label>`).join('')}</div><label class="f" for="qNote">Note (optional)</label><input id="qNote" placeholder="e.g. college on Tuesdays until May">`;
  const title={timeoff:'Ask for time off',swap:'Swap or give away a shift',availability:'When I can\'t work'}[kind];
  $('modalHost').innerHTML=`<div class="modalBack" id="mb"><div class="modal"><h3>${title}</h3>${body}<p class="note" id="qMsg"></p><div class="btns" style="margin-top:12px"><button class="btn" id="qSend">Send to my manager</button><button class="btn ghost" id="mCancel">Cancel</button></div></div></div>`;
  $('mCancel').onclick=closeModal;
  $('qSend').onclick=async()=>{let payload={};
    if(kind==='timeoff'){let f=$('qFrom').value,t=$('qTo').value||f;if(!f){$('qMsg').textContent='Pick the first day.';return}if(t<f)[f,t]=[t,f];payload={from:f,to:t,why:$('qWhy').value}}
    if(kind==='swap'){const s=staffRequest.mine[+$('qShift').value];payload={d:s.d,start:s.start,end:s.end,note:$('qNote').value.trim()}}
    if(kind==='availability'){payload={days:[...document.querySelectorAll('#qDays input:checked')].map(x=>x.value),note:$('qNote').value.trim()}}
    $('qSend').disabled=true;const r=await cloud.client.from('requests').insert({venue_id:cloud.venue,member_id:me.id,kind,payload});
    if(r.error){$('qMsg').textContent=cErr(r.error);$('qSend').disabled=false;return}closeModal();toast('Sent. You\'ll see the answer here.');loadMine()}}

// --- start
async function cloudInit(){if(!cloudOn())return;renderCloudCard();
  try{await loadLib()}catch(e){pill('err','Offline');return}
  // PKCE: the sign-in link or Google/Microsoft redirect comes back with ?code=, which supabase-js swaps for a session itself
  cloud.client=window.supabase.createClient(CLOUD.url,CLOUD.key,{auth:{persistSession:true,autoRefreshToken:true,detectSessionInUrl:true,flowType:'pkce',storageKey:'shiftdesk-auth'}});
  cloud.client.auth.onAuthStateChange((ev,session)=>{cloud.session=session;if(ev==='PASSWORD_RECOVERY')setTimeout(openNewPassword,0)});
  const{data:{session}}=await cloud.client.auth.getSession(); // waits until any ?code= has been swapped for a session
  const q=new URLSearchParams(location.search),errTxt=q.get('error_description');
  if(/[?&](code|error|error_code|error_description)=/.test(location.search)||location.hash.includes('access_token'))history.replaceState(null,'',location.pathname); // only now, after the swap
  if(session){cloud.session=session;const social=await finishSocial();await afterSignIn(social)}
  else{pill(null,'Not signed in');if(errTxt)longToast('Sign-in didn\'t finish: '+errTxt);if(joinCode)setTimeout(()=>openAuth('create'),500)}}
// after tapping a password-reset link: choose a new password
function openNewPassword(){$('modalHost').innerHTML=`<div class="modalBack top" id="mb"><div class="modal"><h3>Choose a new password</h3>
    <label class="f" for="npPass">New password</label><input id="npPass" type="password" autocomplete="new-password" placeholder="At least 8 characters">
    <label class="f" for="npPass2" style="margin-top:8px">Type it again</label><input id="npPass2" type="password" autocomplete="new-password">
    <p class="note" id="npMsg" style="min-height:1em"></p><div class="btns" style="margin-top:6px"><button class="btn" id="npGo">Save new password</button><button class="btn ghost" id="mCancel">Not now</button></div></div></div>`;
  $('mCancel').onclick=closeModal;setTimeout(()=>$('npPass')&&$('npPass').focus(),50);
  $('npGo').onclick=async()=>{const a=$('npPass').value,b=$('npPass2').value,msg=t=>$('npMsg').textContent=t;
    if(a.length<8){msg('The password needs to be at least 8 characters.');return}if(a!==b){msg('The two passwords don\'t match.');return}
    $('npGo').disabled=true;const r=await cloud.client.auth.updateUser({password:a});if(r.error){msg(cErr(r.error));$('npGo').disabled=false;return}closeModal();toast('Password changed')}}
cloudInit();
/*CLOUD-END*/
