'use strict';
const main = document.querySelector('#main');
const modal = document.querySelector('#modal');
const {api, store} = window.MJ;
const safe = window.MJ.esc;
const symbols = {home:'M3 10 12 3l9 7v10h-6v-7H9v7H3Z', courses:'M12 6Q8 3 3 5v14q5-2 9 1 4-3 9-1V5q-5-2-9 1v14',chat:'M4 4h16v13H9l-5 4Z M8 9h8 M8 13h5',assistant:'M4 4h16v13H9l-5 4Z M12 7.5l1 2.5 2.5 1-2.5 1-1 2.5-1-2.5-2.5-1 2.5-1z', guide:'M9 8a3 3 0 1 1 5 2.5q-2 1-2 3 M12 17h.01 M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0',account:'M16 7a4 4 0 1 1-8 0 4 4 0 1 1 8 0 M4 21v-2a8 6 0 0 1 16 0v2',inbox:'M3 13l4-8h10l4 8v7H3Z M3 13h5l2 3h4l2-3h5',stats:'M3 20h18 M6 16v-5 M12 16V5 M18 16V8',progress:'M3 17l6-6 4 4 8-9 M15 6h6v6'};
function ico(key){return '<svg class="ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="'+symbols[key]+'"/></svg>'}
let pending=0, seenPending=null;
// จุดแดงจำนวนคำถามที่รอคำตอบ (อาจารย์และเจ้าหน้าที่)
function paintBadge(){
 const staff=user&&user.role!=='student', n=staff?pending:0;
 const item=document.querySelector('#nav [data-page="inbox"]');
 item?.querySelector('.nav-badge')?.remove();
 if(item&&n)item.insertAdjacentHTML('beforeend','<span class="nav-badge" aria-label="รอคำตอบ '+n+' เรื่อง">'+(n>99?'99+':n)+'</span>');
 const menu=document.querySelector('#menu');menu.querySelector('.nav-dot')?.remove();
 if(n)menu.insertAdjacentHTML('beforeend','<span class="nav-dot">'+n+'</span>');
 document.title=(n?'('+n+') ':'')+'MJ AI';
 if(navigator.setAppBadge)(n?navigator.setAppBadge(n):navigator.clearAppBadge()).catch(()=>{})
}
function announce(count){
 document.querySelector('.toast-new')?.remove();
 const toast=document.createElement('button');toast.className='toast-new';
 toast.innerHTML='<span><b>มีคำถามใหม่จากนักศึกษา</b><small>รอคำตอบ '+count+' เรื่อง · แตะเพื่อเปิดกล่องคำถาม</small></span>';
 toast.onclick=()=>{toast.remove();go('inbox')};document.body.append(toast);setTimeout(()=>toast.remove(),8000)
}
async function pollInbox(){
 if(!user||user.role==='student'){pending=0;seenPending=null;paintBadge();return}
 const who=user.id;
 try{const data=await api('/escalations/count');if(user?.id!==who)return;pending=data.pending;if(seenPending!==null&&pending!==seenPending){if(pending>seenPending)announce(pending);window.dispatchEvent(new Event('mj-inbox'))}seenPending=pending;paintBadge()}catch{}
}
function paintInstall(){
 document.querySelector('.install-btn')?.remove();
 if(!window.MJApp?.canInstall())return;
 const b=document.createElement('button');b.className='install-btn';b.textContent='ติดตั้งเป็นแอป';b.onclick=()=>window.MJApp.install();
 document.querySelector('#profile').before(b)
}
let notes=[], noteMax=null, pushState='', pushNote='';
// แถวเปิดปิดการแจ้งเตือนบนอุปกรณ์ในแผงกระดิ่ง
function pushRow(){
 const [text,action,label]={on:['เด้งเตือนบนเครื่องนี้เปิดอยู่ แม้ปิดแอป','off','ปิด'],off:['ให้เด้งเตือนบนเครื่องนี้ แม้ปิดแอป','on','เปิด'],blocked:['การแจ้งเตือนถูกบล็อกไว้ในการตั้งค่าของเบราว์เซอร์หรืออุปกรณ์'],insecure:['การเด้งเตือนต้องเปิดผ่านลิงก์ https หรือ localhost'],'ios-install':['iPhone และ iPad: เพิ่มไปยังหน้าจอโฮมก่อน แล้วเปิดจากไอคอนนั้น'],unsupported:['เบราว์เซอร์นี้ไม่รองรับการเด้งเตือน']}[pushState]||[];
 return text?'<div class="push-row"><small>'+safe(pushNote||text)+'</small>'+(action?'<button type="button" data-push="'+action+'">'+label+'</button>':'')+'</div>':''
}
async function checkPush(){pushState=await window.MJApp.status('student').catch(()=>'unsupported');paintBell()}
// กระดิ่งของนักศึกษา: คำตอบจากอาจารย์ที่ยังไม่ได้เปิดอ่าน
function paintBell(){
 const wrap=document.querySelector('.bell-wrap'), button=document.querySelector('#bell'), count=wrap.querySelector('.bell-count'), panel=document.querySelector('#bellpanel');
 const mine=user?.role==='student';wrap.hidden=!mine;if(!mine){panel.hidden=true;button.setAttribute('aria-expanded','false');return}
 count.hidden=!notes.length;count.textContent=notes.length>9?'9+':notes.length;
 button.setAttribute('aria-label','การแจ้งเตือน'+(notes.length?' ใหม่ '+notes.length+' รายการ':''));
 const when=at=>new Date(at).toLocaleDateString('th-TH',{day:'numeric',month:'short'})+' '+new Date(at).toLocaleTimeString('th-TH',{hour:'2-digit',minute:'2-digit'});
 panel.innerHTML='<h2>การแจ้งเตือน</h2>'+(notes.length?notes.map(n=>'<button type="button" class="note-item" data-conversation="'+n.conversation_id+'"><em class="new-dot"></em><div><b>พี่ MJ ตอบแล้ว'+(n.course_name?' · วิชา'+safe(n.course_name):'')+'</b><span>'+safe(n.content)+'</span><small>'+safe(n.title)+' · '+when(n.at)+'</small></div></button>').join(''):'<p>ยังไม่มีคำตอบใหม่จากอาจารย์</p>')+pushRow()
}
async function pollNotes(){
 if(user?.role!=='student'){notes=[];noteMax=null;paintBell();return}
 const who=user.id;
 try{
  const list=await api('/notifications');if(user?.id!==who)return;
  const newest=list[0]?.id??0, same=JSON.stringify(list)===JSON.stringify(notes);
  if(noteMax!==null&&newest>noteMax){const wrap=document.querySelector('.bell-wrap');wrap.classList.remove('ring');void wrap.offsetWidth;wrap.classList.add('ring')}
  noteMax=Math.max(noteMax??0,newest);notes=list;if(!same||document.querySelector('.bell-wrap').hidden)paintBell()
 }catch{}
}
function toggleBell(open){const panel=document.querySelector('#bellpanel');panel.hidden=!open;document.querySelector('#bell').setAttribute('aria-expanded',String(open))}
const roleNames={student:'นักศึกษา',teacher:'อาจารย์',admin:'เจ้าหน้าที่'};
let user=null, publicCourses=[], demoAccounts=[];
let cleanup, slide=0, selectedCourse=null, afterLogin='';
const role=()=>user?.role||'student';
const shownCourses=()=>user?user.courses:publicCourses;
const navs=()=>[['home','หน้าหลัก'],...(role()==='admin'?[['inbox','กล่องคำถามทั่วไป']]:role()==='teacher'?[['assistant','ผู้ช่วยสอน'],['courses','วิชาของฉัน'],['inbox','กล่องคำถาม'],['stats','สถิติรายวิชา']]:[['courses','รายวิชา'],['chat','แชตกับพี่ MJ'],['progress','พัฒนาการของฉัน']]),['guide','วิธีใช้งาน']];
function go(page){if(location.hash==='#'+page)render();else location.hash=page}
function closeSide(){document.body.classList.remove('sideopen');document.querySelector('#menu').setAttribute('aria-expanded','false')}
function closeModal(){modal.close()}
async function loadMe(){user=store.get()?await api('/me'):null;return user}
async function login(username,password){
 const result=await api('/auth/login',{method:'POST',body:{username,password}});
 slide=0;store.set(result.token);window.MJDocs.reset();await loadMe();closeModal();selectedCourse=null;seenPending=null;pending=0;pollInbox();notes=[];noteMax=null;paintBell();pollNotes();
 const dest=afterLogin&&navs().some(n=>n[0]===afterLogin)?afterLogin:'home';afterLogin='';go(dest)}
function logout(){slide=0;store.set('');user=null;afterLogin='';selectedCourse=null;window.MJDocs.reset();pending=0;seenPending=null;paintBadge();notes=[];noteMax=null;paintBell();toggleBell(false)}
// บัญชีสาธิตแยกเป็นกลุ่มตามบทบาท ให้เลือกได้ในแวบเดียว
const groups={student:['มุมนักศึกษา','ถามพี่ MJ · ทำข้อฝึก · ดูพัฒนาการ','M2 9l10-5 10 5-10 5L2 9zm4 2.500V16c3 2.500 9 2.500 12 0v-4.500M22 9v6'],teacher:['มุมอาจารย์','ตอบคำถาม · ผู้ช่วยสอน · เอกสารวิชา','M4 4h16v11H4zM8 20h8M12 15v5M8 8h8M8 11h5'],admin:['เจ้าหน้าที่','ตอบคำถามทั่วไป','M12 12a4 4 0 100-8 4 4 0 000 8zm-8 9c1-4 4-6 8-6s7 2 8 6']};
function picker(list){
 const mark=d=>'<svg viewBox="0 0 24 24" aria-hidden="true"><path d="'+d+'"/></svg>';
 const card=u=>{const taught=u.role==='teacher'?publicCourses.filter(c=>c.teacher===u.name).map(c=>c.name):[];
  return '<button class="acct" data-id="'+safe(u.username)+'"><span class="face" aria-hidden="true">'+safe((u.name.replace(/^อ\./,'').match(/[ก-ฮA-Za-z]/)||['?'])[0])+'</span><span class="who"><b>'+safe(u.name)+'</b><small>'+(taught.length?'สอน '+safe(taught.join(' · ')):roleNames[u.role])+'</small></span><i aria-hidden="true">→</i></button>'};
 return '<div class="picker">'+['student','teacher','admin'].filter(r=>list.some(u=>u.role===r)).map(r=>'<section class="role-group '+r+'" aria-label="'+groups[r][0]+'"><header><span class="role-icon">'+mark(groups[r][2])+'</span><div><h3>'+groups[r][0]+'</h3><p>'+groups[r][1]+'</p></div></header>'+list.filter(u=>u.role===r).map(card).join('')+'</section>').join('')+'</div>'}
function accounts(dest='',filter=''){
 afterLogin=dest;
 const list=demoAccounts.filter(u=>!filter||u.role===filter);
 document.querySelector('#modalbody').innerHTML='<h2>เลือกบัญชีสาธิต</h2><p class="muted">กดชื่อเพื่อเข้าดูได้เลย ไม่ต้องใส่รหัสผ่าน · ข้อมูลตัวอย่าง กรุณาอย่าพิมพ์ข้อมูลส่วนตัว</p>'+picker(list)+
 '<details><summary>เข้าด้วยชื่อผู้ใช้และรหัสผ่านเดโม</summary><form class="loginform"><label>ชื่อผู้ใช้<input class="field" required name="username" autocapitalize="none" autocomplete="off" placeholder="student1"></label><label>รหัสผ่าน<input class="field" required type="password" name="password" autocomplete="off"></label><small class="muted">รหัสผ่านทุกบัญชีสาธิต demo1234</small><button class="btn">เข้าสู่ระบบ</button></form></details><div class="loginerror" role="status"></div>'+
 (user?'<button class="textbtn" id="leave">ออกจากบัญชีสาธิต</button>':'');
 const attempt=(name,password)=>login(name,password).catch(e=>{document.querySelector('.loginerror').textContent=e.message});
 document.querySelectorAll('.acct').forEach(b=>b.onclick=()=>attempt(b.dataset.id,'demo1234'));
 document.querySelector('.loginform').onsubmit=e=>{e.preventDefault();const f=new FormData(e.target);attempt(String(f.get('username')),String(f.get('password')))};
 api('/demo/status').then(s=>{
  if(!s.reset||document.querySelector('#demoreset'))return;
  const b=document.createElement('button');b.type='button';b.id='demoreset';b.className='textbtn';b.textContent='คืนค่าข้อมูลเดโมเป็นจุดเริ่มต้น';
  b.onclick=async()=>{if(!window.confirm('คืนค่าข้อมูลเดโม? แชต คำตอบ และเอกสารที่เพิ่มหลังจุดบันทึกจะหายทั้งหมด'))return;b.disabled=true;b.textContent='กำลังคืนค่า…';try{await api('/demo/reset',{method:'POST'});store.set('');location.hash='home';location.reload()}catch(error){b.disabled=false;document.querySelector('.loginerror').textContent=error.message}};
  document.querySelector('#modalbody').append(b)
 }).catch(()=>{});
 const leave=document.querySelector('#leave');if(leave)leave.onclick=async()=>{await window.MJApp.disable(role()==='student'?'student':'staff').catch(()=>{});logout();closeModal();go('home')};if(!modal.open)modal.showModal()
}
function requestChat(id=null){selectedCourse=id;if(!user)accounts('chat','student');else go('chat')}
function requestProgress(){if(!user)accounts('progress','student');else go('progress')}
const slides=[
 {title:'เรียนไปด้วยกัน<br>กับพี่ MJ',body:'ถามเรื่องที่เรียน ทบทวนจากเอกสารรายวิชา และเปิดดูที่มาของคำตอบได้ในแชตเดียว',img:'hero',action:'เริ่มคุยกับพี่ MJ'},
 {title:'เห็นที่มา<br>ของทุกบทเรียน',body:'ถามเรื่องในบทเรียน แล้วกดแหล่งอ้างอิงเพื่อเปิดเอกสารหน้านั้นได้ทันที',img:'teach',action:'ลองถามเรื่องบทเรียน'},
 {title:'ถามครั้งเดียว<br>เรียนรู้ได้ทั้งห้อง',body:'เมื่อเอกสารยังตอบไม่ได้ พี่ MJ ส่งเรื่องให้อาจารย์ แล้วเก็บคำตอบไว้ใช้กับคำถามครั้งต่อไป',img:'ask',action:'ลองส่งคำถาม'}];
// ป้ายหน้าหลักของอาจารย์: ปุ่มพาไปหน้าที่ใช้ทำงานนั้น
const teacherSlides=[
 {title:'เตรียมสอน<br>กับเอ็มเจ',body:'ออกข้อสอบจากเอกสารของวิชา ตรวจร่างข้อสอบ และวางแผนคาบสอนได้ในแชตเดียว',img:'hero',action:'เปิดผู้ช่วยสอน',page:'assistant'},
 {title:'ปรับสไลด์<br>ให้ดีขึ้นทุกรอบ',body:'ให้เอ็มเจช่วยตรวจสไลด์ พอสอนไปแล้ว เรื่องที่นักศึกษาถามบ่อยจะช่วยบอกว่าหน้าไหนควรอธิบายเพิ่ม',img:'teach',action:'ไปที่เอกสารของวิชา',page:'courses'},
 {title:'ตอบครั้งเดียว<br>ถึงทุกคนที่ถาม',body:'คำถามที่เอกสารตอบไม่ได้จะมารอที่กล่องคำถาม คำตอบของอาจารย์ใช้กับคนถัดไปได้ด้วย',img:'ask',action:'เปิดกล่องคำถาม',page:'inbox'}];
const banners=()=>role()==='teacher'?teacherSlides:slides;
function hero(){const slides=banners(),s=slides[slide];return '<section class="hero" aria-label="แนะนำการใช้งาน แบบสไลด์"><div class="hero-body"><h2>'+s.title+'</h2><p>'+s.body+'</p><button class="btn" data-start><img src="assets/icons/chat.svg" alt="">'+s.action+'</button></div><img class="portrait" src="assets/'+s.img+'.webp" alt="'+(role()==='teacher'?'เอ็มเจ ผู้ช่วยสอน':'พี่ MJ ผู้ช่วยติว')+'"><div class="dots">'+slides.map((x,i)=>'<button data-slide="'+i+'" aria-label="สไลด์ '+(i+1)+' '+x.title.replace('<br>',' ')+'" aria-pressed="'+(i===slide)+'"></button>').join('')+'</div></section>'}
function diagram(i){
 const arts=[
 '<g transform="rotate(-12 95 54)"><path d="M0 18h26l14 14h28 M0 54h68 M0 89h28l20-16h20 M120 32h16l19-19h26 M120 54h56 M120 74h16l18 18h24"/><rect x="65" y="21" width="57" height="64" rx="9"/><rect x="76" y="33" width="35" height="40" rx="4"/><path d="M83 49h20m-20 7h13 M75 21v-9m12 9V9m13 12V9m11 12v-9M75 86v10m12-10v13m13-13v13m11-13v10"/></g>',
 '<g transform="rotate(-9 95 50)"><rect x="40" y="10" width="100" height="78" rx="6"/><path d="M40 25h100 M48 18h1m5 0h1m5 0h1 M77 42l-13 11 13 10m21-23-9 27m20-24 12 10-12 10"/><path opacity=".6" d="M34 32H23v67h98v-8"/></g>',
 '<g transform="rotate(-9 92 50)"><path d="M31 15h85q4 0 4 5v38q0 4-5 4H66L49 77V62H32q-4 0-4-5V21q0-6 3-6Z"/><path d="M123 43h26v44h-13v12l-17-12H79V69 M50 47l9-22 10 22m-16-8h12 M78 29q15-4 15 9v10m-1-10q-20-4-16 7 3 7 15-1"/></g>'
 ];return '<svg viewBox="0 0 180 100" fill="none" aria-hidden="true"><g stroke="#eff9de" opacity=".83" stroke-width="1.8" stroke-linejoin="round" stroke-linecap="round">'+arts[i%3]+'</g></svg>'}
function courseGrid(){return '<div class="coursegrid">'+shownCourses().map((c,i)=>{let no=i;return '<button class="course" data-course="'+c.id+'"><span class="art c'+no%3+'"><code>'+safe(c.code)+'</code>'+diagram(no)+'</span><span class="coursecopy"><strong>'+safe(c.name)+'</strong><small>'+safe(c.teacher||'รายวิชาสาธิต')+'</small></span></button>'}).join('')+'</div>'}
function heading(title,desc){return '<div class="heading"><div><h1>'+safe(title)+'</h1>'+(desc?'<p>'+safe(desc)+'</p>':'')+'</div></div>'}
function action(icon,title,sub,page){return '<button class="actionrow" data-go="'+page+'"><span class="tile">'+ico(icon)+'</span><span><b>'+title+'</b><small>'+sub+'</small></span></button>'}
function home(){
 if(role()!=='student'){const t=role()==='teacher';return heading('พื้นที่การสอน',t?'สวัสดีครับ '+user.name:user.name)+(t?hero()+'<div class="sectionbar"><h2>ทางลัด</h2></div>':'')+'<div class="actiongrid">'+(t?action('assistant','ผู้ช่วยสอน','ออกข้อสอบ ตรวจร่าง เตรียมคาบ ดูภาพรวมห้อง','assistant'):'')+action('inbox','กล่องคำถาม','เปิดคำถามที่รอคำตอบจากคุณ','inbox')+(t?action('courses','วิชาของฉัน','จัดการเอกสารและคลังถาม–ตอบ','courses')+action('stats','สถิติรายวิชา','จำนวนคำถามของแต่ละวิชา','stats'):'')+'</div>'+(t?'<div class="sectionbar"><h2>รายวิชาที่ดูแล</h2></div>'+courseGrid():'')}
 return heading('พื้นที่การเรียนรู้',user?'สวัสดี '+user.name+' วันนี้อยากทบทวนวิชาไหนครับ?':'ห้องเรียนและผู้ช่วยติวของคุณ')+hero()+'<div class="sectionbar"><h2>'+(user?'วิชาของฉัน':'สำรวจรายวิชา')+'</h2><button class="textbtn" data-go="courses">ดูรายวิชาทั้งหมด</button></div>'+courseGrid()+'<div class="sectionbar"><h2>ทางลัด</h2></div><div class="actiongrid">'+action('chat','ห้องแชต','ถามต่อหรือกลับไปอ่านคำตอบในแชต','chat')+action('guide','วิธีใช้งาน','ดูวิธีถาม เปิดที่มา และติดตามคำตอบ','guide')+'</div>'
}
function guide(){return heading('วิธีใช้งาน','ทดลองวงจรการติวด้วยบัญชีสาธิต')+'<button type="button" class="btn" data-welcome>ดูวิดีโอแนะนำ</button>'+'<div class="panel guide">'+[
 ['เริ่มจากคำถามของนักศึกษา','เลือกบัญชีนักศึกษา เปิดแชต เลือกวิชา แล้วถามเรื่องในบทเรียน กดแหล่งอ้างอิงเพื่อเปิดเอกสารหน้านั้น'],
 ['ส่งคำถามที่ต้องให้อาจารย์ยืนยัน','ถามเรื่องที่เอกสารไม่ได้บอก เช่น วันสอบหรือการส่งงาน จากนั้นสลับเป็นบัญชีอาจารย์ของวิชานั้น เปิดกล่องคำถามและพิมพ์คำตอบ'],
 ['ใช้คำตอบจากคลัง','กลับมาที่แชตเพื่ออ่านคำตอบ แล้วลองใช้บัญชีนักศึกษาอีกคนที่ลงวิชาเดียวกันถามเรื่องเดิม คำตอบที่อาจารย์ให้ไว้จะนำมาใช้ได้ทันที'],
 ['ข้อมูลของคุณไปไหน','แชตและผลข้อฝึกรายคนเห็นได้เฉพาะเจ้าของบัญชี อาจารย์เห็นคำถามที่ส่งต่อโดยไม่มีชื่อผู้ถาม และเห็นภาพรวมของห้อง (หัวข้อที่ถูกถามบ่อยและคะแนนเฉลี่ยของข้อฝึก) ซึ่งแสดงเมื่อมีนักศึกษาตั้งแต่สองคนขึ้นไปและไม่ระบุตัวระบบไม่นำข้อมูลไปฝึกโมเดล AI คำถามและเนื้อหาที่เกี่ยวข้องถูกส่งให้บริการ Google Gemini ประมวลผล โดยตัดชื่อบัญชี รหัสนักศึกษา เบอร์โทร อีเมล และเลขบัตรประชาชนที่ตรวจพบออกก่อน คุณลบข้อมูลของตัวเองได้ที่หน้าพัฒนาการของฉัน'],
 ['เปิดเอกสาร แชร์ และดาวน์โหลด','กดแหล่งอ้างอิงใต้คำตอบ หรือปุ่มเอกสารวิชาบนหัวแชต เอกสารจะเปิดเป็นแท็บในหน้าเว็บ ปุ่มแชร์ส่งไฟล์ไป AirDrop หรือแอปจดโน้ตได้บนอุปกรณ์ที่รองรับ ใช้เพื่อการเรียนของตัวเองเท่านั้น'],
 ['ติดตั้งเป็นแอป','คอมพิวเตอร์และ Android: กดปุ่มติดตั้งเป็นแอปที่แถบเมนู หรือไอคอนติดตั้งในช่องที่อยู่ของเบราว์เซอร์ iPhone และ iPad: เปิดด้วย Safari กดแชร์ แล้วเลือกเพิ่มไปยังหน้าจอโฮม อาจารย์เปิดการแจ้งเตือนได้ที่หน้ากล่องคำถาม'],
 ['ผู้ช่วยสอนของอาจารย์','เมนูผู้ช่วยสอนช่วยออกข้อสอบพร้อมเฉลย ตรวจร่างข้อสอบ เตรียมคาบสอน และสรุปภาพรวมห้องเรียน ร่างข้อสอบและไฟล์แนบอยู่ในบทสนทนาของอาจารย์เท่านั้น ภาพรวมไม่ระบุตัวนักศึกษา'],
 ['ข้อมูลในระบบนี้','บัญชี รายวิชา และเอกสารเป็นข้อมูลจำลองเพื่อสาธิต คำตอบสร้างโดย AI และอาจผิดพลาดได้ ตรวจสอบจากแหล่งอ้างอิงเสมอ กรุณาอย่าพิมพ์ข้อมูลส่วนตัว']].map(([a,b],i)=>'<details '+(i===0?'open':'')+'><summary>'+a+'</summary><p>'+b+'</p></details>').join('')+'</div>'}
function wire(){
 main.querySelectorAll('[data-go]').forEach(b=>b.onclick=()=>b.dataset.go==='chat'?requestChat():go(b.dataset.go));main.querySelectorAll('[data-course]').forEach(b=>b.onclick=()=>{if(role()==='teacher'){selectedCourse=+b.dataset.course;go('courses')}else requestChat(+b.dataset.course)});
 const intro=main.querySelector('[data-welcome]');if(intro){intro.style.marginBottom='14px';intro.onclick=()=>window.MJWelcome.show()}
 const heroEl=main.querySelector('.hero');
 if(heroEl){const change=i=>{slide=(i+banners().length)%banners().length;heroEl.outerHTML=hero();wire()};let x=0,y=0;heroEl.ontouchstart=e=>{x=e.touches[0].clientX;y=e.touches[0].clientY};heroEl.ontouchend=e=>{const dx=e.changedTouches[0].clientX-x;if(Math.abs(dx)>55&&Math.abs(dx)>Math.abs(e.changedTouches[0].clientY-y))change(slide+(dx<0?1:-1))};heroEl.querySelectorAll('[data-slide]').forEach(b=>b.onclick=()=>{change(+b.dataset.slide);main.querySelector('[data-slide="'+slide+'"]').focus({preventScroll:true})});heroEl.querySelector('[data-start]').onclick=()=>role()==='teacher'?go(teacherSlides[slide].page):requestChat(slide?shownCourses()[0]?.id:null)}
}
function render(){if(typeof cleanup==='function')cleanup();cleanup=null;closeSide();const options=navs();let view=location.hash.slice(1)||'home';if(!options.some(n=>n[0]===view))view='home';if((view==='chat'||view==='progress')&&!user){const wanted=view;history.replaceState(null,'','#home');view='home';accounts(wanted,'student')}
 document.querySelector('#nav').innerHTML=options.map(([k,label])=>(k==='guide'?'<hr class="navsep">':'')+'<button class="navitem '+(k===view?'active':'')+'" '+(k===view?'aria-current="page"':'')+' data-page="'+k+'">'+ico(k)+'<span>'+label+'</span></button>').join('');document.querySelectorAll('[data-page]').forEach(b=>b.onclick=()=>{closeSide();b.dataset.page==='chat'?requestChat():b.dataset.page==='progress'?requestProgress():go(b.dataset.page)});
 document.querySelector('#pageTitle').textContent=options.find(n=>n[0]===view)[1];document.querySelector('#profile').innerHTML='<span class="usericon">'+ico('account')+'</span><span><b>'+safe(user?.name||'ผู้เยี่ยมชม')+'</b><small>'+safe(user?roleNames[user.role]+' · สลับบัญชี':'เลือกบัญชีสาธิต')+'</small></span>';
 main.innerHTML='';
 if(view==='chat'){cleanup=window.studentPage(user,main,selectedCourse);selectedCourse=null}
 else if(view==='progress'){cleanup=window.progressPage(main,requestChat,user?.id)}
 else if(view==='assistant'&&user&&role()==='teacher'){cleanup=window.studentPage(user,main,null)}
 else if(user&&role()!=='student'&&['inbox','stats','courses'].includes(view)){cleanup=window.staffPage(user,view,main,selectedCourse,loadMe);selectedCourse=null}
 else{main.innerHTML=view==='home'?home():view==='guide'?guide():heading(user?'วิชาของฉัน':'รายวิชาสาธิต','เลือกวิชาเพื่อเริ่มบทสนทนา')+courseGrid();wire()}
 paintBadge();paintBell();toggleBell(false);
 window.scrollTo(0,0)
}
document.querySelector('#profile').onclick=document.querySelector('#accounts').onclick=()=>accounts();
document.querySelector('#dismiss').onclick=closeModal;modal.onclick=e=>{if(e.target===modal){const r=modal.getBoundingClientRect();if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)closeModal()}};
document.querySelector('#menu').onclick=()=>{document.body.classList.add('sideopen');document.querySelector('#menu').setAttribute('aria-expanded','true')};document.querySelector('.scrim').onclick=document.querySelector('#closemenu').onclick=closeSide;document.addEventListener('keydown',e=>{if(e.key==='Escape')closeSide()});window.addEventListener('hashchange',render);
window.addEventListener('mj-logout',()=>{if(!user&&!store.get())return;logout();go('home');accounts()});
// เว็บที่เปิดสาธารณะต้องใส่รหัสเข้าก่อน
function gate(message){
 const tried=!!window.MJ.access.get();
 document.querySelector('#accounts').hidden=true;document.querySelector('#side').hidden=true;document.querySelector('.layout').classList.add('gated');
 main.innerHTML='<form class="gate panel"><img src="assets/ask.webp" alt=""><h1>MJ AI</h1><p>ใส่รหัสเข้าเว็บสาธิตที่ได้รับจากทีม</p><input class="field" type="password" required autocomplete="off" aria-label="รหัสเข้าเว็บ"><button class="btn">เข้าใช้งาน</button><small class="muted">ผลงานต้นแบบของนักศึกษามหาวิทยาลัยแม่โจ้</small><p class="loginerror" role="status">'+safe(message==='access_code'?(tried?'รหัสไม่ถูกต้อง':''):message)+'</p></form>';
 main.querySelector('form').onsubmit=e=>{e.preventDefault();window.MJ.access.set(main.querySelector('input').value.trim());location.reload()};
 main.querySelector('input').focus()
}
(async()=>{
 try{[publicCourses,demoAccounts]=await Promise.all([api('/public/courses'),api('/auth/demo-accounts')]);await loadMe()}
 catch(error){if(error.message==='access_code'||error.message.startsWith('ลองรหัสผิด')){gate(error.message);return}if(!store.get()){main.innerHTML=heading('ยังเปิดระบบไม่ได้',error.message);return}logout()}
 document.querySelector('#bell').onclick=()=>{const open=document.querySelector('#bellpanel').hidden;toggleBell(open);paintBell();if(open){pushNote='';checkPush()}};
 document.querySelector('#bellpanel').onclick=e=>{const push=e.target.closest('[data-push]');if(push){push.disabled=true;pushNote='';(push.dataset.push==='on'?window.MJApp.enable('student'):window.MJApp.disable('student')).catch(error=>{pushNote='ตั้งค่าไม่สำเร็จ: '+error.message}).then(checkPush);return}const item=e.target.closest('[data-conversation]');if(!item)return;toggleBell(false);window.MJChats.open(Number(item.dataset.conversation));if(location.hash!=='#chat')go('chat')};
 document.addEventListener('pointerdown',e=>{if(!e.target.closest('.bell-wrap'))toggleBell(false)});
 document.querySelector('.bell-wrap').addEventListener('pointerdown',e=>e.stopPropagation());document.addEventListener('keydown',e=>{if(e.key==='Escape')toggleBell(false)});
 window.addEventListener('mj-read',pollNotes);
 render();pollInbox();pollNotes();paintInstall();setInterval(pollInbox,6000);setInterval(pollNotes,5000);window.addEventListener('mj-install',paintInstall);
 window.MJWelcome.show();
})();
