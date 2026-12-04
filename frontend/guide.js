'use strict';
// หน้าวิธีใช้งาน: อินโฟกราฟิกทีละแผ่น เลื่อนดูได้ กดขยายได้ และกดไปลองฟีเจอร์จริงได้
(()=>{
 // [เลขภาพ, ใครใช้, หัวข้อ, สีพื้น, สีเน้น, หน้าที่ลองได้, คำโปรย, ขั้นตอน, หมายเหตุ]
 const pages=[
  ['01','all','เริ่มใช้งาน MJ AI','#dccdfa','#573c9c','accounts','ผู้ช่วยติวของนักศึกษา และผู้ช่วยสอนของอาจารย์',
   ['เปิดลิงก์เว็บ (ใส่รหัสเข้าเว็บถ้าระบบถาม)','กดปุ่ม “บัญชีสาธิต”','เลือกมุมนักศึกษา หรือมุมอาจารย์'],'บัญชีและข้อมูลเป็นตัวอย่าง อย่าพิมพ์ข้อมูลส่วนตัว'],
  ['02','student','ถามพี่ MJ ได้เลย','#bfe9da','#1a6249','chat','ถามเป็นภาษาพูด ได้คำตอบที่ตรวจที่มาได้',
   ['เข้าเมนู “แชตกับพี่ MJ”','เลือกวิชาทางซ้าย','พิมพ์คำถาม แล้วกดส่ง','กดชื่อเอกสารใต้คำตอบ เพื่อเปิดอ่านหน้านั้น'],''],
  ['03','student','พี่ไม่รู้ พี่ถามอาจารย์ให้','#bfe0fb','#1d5681','chat','เรื่องสอบ คะแนน กำหนดส่ง ถ้าไม่มีในเอกสาร จะไม่เดา',
   ['ถามได้ตามปกติ','ระบบส่งคำถามถึงอาจารย์ (อาจารย์ไม่เห็นว่าใครถาม)','รอแจ้งเตือนที่รูปกระดิ่ง','คำตอบของอาจารย์จะอยู่ในแชตเดิม'],''],
  ['04','student','แนบรูปหรือไฟล์มาถาม','#fde0b8','#874a10','chat','โจทย์ วิธีทำ แผนภาพ โค้ด หรือสไลด์',
   ['กดรูปคลิปหนีบกระดาษข้างช่องพิมพ์','เลือกรูป หรือไฟล์ PDF / PPTX (ไม่เกิน 15 MB)','พิมพ์ว่าอยากให้ช่วยอะไร (ไม่พิมพ์ก็ได้)','พี่ MJ อธิบาย หรือตรวจคำตอบให้'],'อย่าถ่ายติดชื่อหรือรหัสนักศึกษา · AI ตรวจผิดได้'],
  ['05','student','ติวสอบด้วยควิซ','#e3ecb4','#4f5f17','chat','รู้ว่าแม่นเรื่องไหน ควรอ่านอะไรเพิ่ม',
   ['พิมพ์ “ติวกลางภาคให้หน่อย”','เลือกบท และจำนวนข้อ 5–20 ข้อ','ทำทีละข้อ ตอบแล้วรู้เฉลยทันที','จบชุดได้จุดแข็ง เรื่องที่ควรเน้น และเลขหน้า'],'ข้อฝึกจากเอกสาร ไม่ใช่ข้อสอบจริง'],
  ['06','student','ดูพัฒนาการของตัวเอง','#bfe9da','#1a6249','progress','ยิ่งฝึก แรงก์ยิ่งสูง',
   ['เข้าเมนู “พัฒนาการของฉัน”','ดูแรงก์ XP และเหรียญรายบท','กด “ลุยเลย” ที่ภารกิจถัดไป'],'ผลรายคนเห็นได้เฉพาะเจ้าของบัญชี ลบข้อมูลตัวเองได้'],
  ['07','teacher','ตั้งค่าวิชาของฉัน','#fdd3aa','#873e0f','courses','ใช้เอกสารที่มีอยู่แล้ว',
   ['เมนู “วิชาของฉัน” กด “สร้างวิชา”','ลากไฟล์ PDF PPTX หรือรูป มาวาง','เรื่องสั้น ๆ เช่น วันสอบ ห้องสอบ กด “เพิ่มโน้ตสั้น”','รอสถานะ “พร้อมใช้”'],'นักศึกษาในวิชาเปิดอ่านและดาวน์โหลดเอกสารได้'],
  ['08','teacher','ตอบครั้งเดียว ได้ทั้งห้อง','#fdd0c6','#8f3729','inbox','คำถามที่ระบบตอบไม่ได้จะรออยู่ในกล่อง',
   ['กด “เปิดการแจ้งเตือน” ที่หน้ากล่องคำถาม','เลือกคำถาม พิมพ์คำตอบ','กด “ส่งคำตอบและบันทึกเข้าคลัง”','คนต่อไปที่ถามเรื่องเดียวกันได้คำตอบทันที'],''],
  ['09','teacher','ผู้ช่วยสอน','#fae5a8','#75500f','assistant','พิมพ์สั่งเหมือนคุยกับผู้ช่วย',
   ['“สัปดาห์นี้นักศึกษาติดเรื่องอะไร”','“ออกข้อสอบปรนัย 10 ข้อ บทที่ 1 ถึง 3”','“รีวิวสไลด์” แล้วติ๊กข้อที่จะแก้','“ช่วยวางแผนคาบสอน”'],'ภาพรวมไม่ระบุตัวนักศึกษา · ร่างข้อสอบไม่เข้าคลังที่ใช้ตอบนักศึกษา · อาจารย์ตรวจก่อนใช้จริง'],
  ['10','all','ติดตั้งเป็นแอป','#dccdfa','#573c9c','','ใช้ได้ทั้งคอม แท็บเล็ต และมือถือ',
   ['คอมและ Android: กด “ติดตั้งเป็นแอป” ที่แถบเมนู','iPhone และ iPad: เปิดด้วย Safari กดแชร์','เลือก “เพิ่มไปยังหน้าจอโฮม”','เปิดแอป แล้วอนุญาตการแจ้งเตือน'],'คำตอบสร้างโดย AI อาจผิดได้ ตรวจจากแหล่งอ้างอิงเสมอ']
 ];
 const filters=[['all','ทั้งหมด'],['student','มุมนักศึกษา'],['teacher','มุมอาจารย์']];
 const who={all:'ทุกคน',student:'นักศึกษา',teacher:'อาจารย์'};
 const tries={chat:'ลองในแชตเลย',progress:'ดูพัฒนาการของฉัน',courses:'ไปที่วิชาของฉัน',inbox:'เปิดกล่องคำถาม',assistant:'เปิดผู้ช่วยสอน'};
 const about=[
  ['ข้อมูลของคุณไปไหน','แชตและผลข้อฝึกรายคนเห็นได้เฉพาะเจ้าของบัญชี อาจารย์เห็นคำถามที่ส่งต่อโดยไม่มีชื่อผู้ถาม และเห็นภาพรวมของห้อง (หัวข้อที่ถูกถามบ่อยและคะแนนเฉลี่ยของข้อฝึก) ซึ่งแสดงเมื่อมีนักศึกษาตั้งแต่สองคนขึ้นไปและไม่ระบุตัว ระบบไม่นำข้อมูลไปฝึกโมเดล AI คำถามและเนื้อหาที่เกี่ยวข้องถูกส่งให้บริการ Google Gemini ประมวลผล โดยตัดชื่อบัญชี รหัสนักศึกษา เบอร์โทร อีเมล และเลขบัตรประชาชนที่ตรวจพบออกก่อน คุณลบข้อมูลของตัวเองได้ที่หน้าพัฒนาการของฉัน'],
  ['เอกสาร และข้อมูลในระบบนี้','เอกสารรายวิชาเปิดเป็นแท็บในหน้าเว็บ ปุ่มแชร์ส่งไฟล์ไป AirDrop หรือแอปจดโน้ตได้บนอุปกรณ์ที่รองรับ ใช้เพื่อการเรียนของตัวเองเท่านั้น บัญชี รายวิชา และเอกสารเป็นข้อมูลจำลองเพื่อสาธิต คำตอบสร้างโดย AI และอาจผิดพลาดได้ ตรวจสอบจากแหล่งอ้างอิงเสมอ กรุณาอย่าพิมพ์ข้อมูลส่วนตัว']];
 const src=(p,small)=>'assets/guide/'+p[0]+(small?'-s':'')+'.webp';
 const arrow=d=>'<svg viewBox="0 0 24 24" aria-hidden="true"><path d="'+(d<0?'M15 5l-7 7 7 7':'M9 5l7 7-7 7')+'"/></svg>';

 // main: พื้นที่หน้า, app: {user, head, go, accounts} จาก app.js คืนฟังก์ชันเก็บกวาด
 window.guidePage=(main,app)=>{
  const role=app.user?.role;
  let filter=role==='student'||role==='teacher'?role:'all', at=0;
  const list=()=>pages.filter(p=>filter==='all'||p[1]==='all'||p[1]===filter);
  main.innerHTML=app.head+
   '<div class="gd-bar"><div class="gd-tabs" role="group" aria-label="เลือกมุมมอง">'+filters.map(([k,t])=>'<button type="button" data-filter="'+k+'">'+t+'</button>').join('')+'</div>'+
   '<button type="button" class="btn secondary" data-welcome>▶ ดูวิดีโอแนะนำ</button></div>'+
   '<section class="gd" aria-roledescription="สไลด์" aria-label="วิธีใช้งานเป็นภาพ">'+
    '<div class="gd-show"><div class="gd-steps"></div>'+
     '<div class="gd-view"><button type="button" class="gd-nav prev" data-move="-1" aria-label="ภาพก่อนหน้า">'+arrow(-1)+'</button>'+
      '<button type="button" class="gd-card" aria-label="ขยายภาพ"><img alt="" width="1080" height="1350"></button>'+
      '<button type="button" class="gd-nav next" data-move="1" aria-label="ภาพถัดไป">'+arrow(1)+'</button></div>'+
     '<p class="gd-hint">แตะภาพเพื่อขยาย · ปัดหรือกดลูกศรเพื่อเปลี่ยน</p></div>'+
    '<div class="gd-side"><div class="gd-now" aria-live="polite"></div><ol class="gd-list"></ol></div>'+
   '</section>'+
   '<div class="panel guide gd-about">'+about.map(([a,b])=>'<details><summary>'+a+'</summary><p>'+b+'</p></details>').join('')+'</div>'+
   '<dialog class="gd-zoom" aria-label="ภาพขยาย"><button type="button" class="gd-close" aria-label="ปิด">×</button><button type="button" class="gd-nav prev" data-move="-1" aria-label="ภาพก่อนหน้า">'+arrow(-1)+'</button><img alt=""><button type="button" class="gd-nav next" data-move="1" aria-label="ภาพถัดไป">'+arrow(1)+'</button></dialog>';
  const $=s=>main.querySelector(s), box=$('.gd'), card=$('.gd-card'), img=card.querySelector('img'), zoom=$('.gd-zoom'), big=zoom.querySelector('img'), items=$('.gd-list');

  const text=p=>'<details class="gd-text"><summary>อ่านเป็นข้อความ</summary><p>'+p[6]+'</p><ol>'+p[7].map(s=>'<li>'+s+'</li>').join('')+'</ol>'+(p[8]?'<small>'+p[8]+'</small>':'')+'</details>';
  const button=p=>{
   if(p[5]==='accounts')return '<button type="button" class="btn gd-try" data-try="accounts">'+(app.user?'สลับบัญชีสาธิต':'เลือกบัญชีสาธิต')+' →</button>';
   if(!p[5])return '';
   const ok=role===p[1];
   return '<button type="button" class="btn gd-try" data-try="'+p[5]+'">'+(ok?tries[p[5]]:'เข้ามุม'+who[p[1]]+'เพื่อลอง')+' →</button>';
  };
  function show(n,dir){
   const all=list();at=(n+all.length)%all.length;const p=all[at];
   box.style.setProperty('--tint',p[3]);box.style.setProperty('--ink',p[4]);
   img.src=big.src=src(p);img.alt=big.alt=p[2]+' '+p[6]+' '+p[7].join(' ');
   if(dir){card.classList.remove('from-left','from-right');void card.offsetWidth;card.classList.add(dir<0?'from-left':'from-right')}
   $('.gd-steps').innerHTML=all.map((_,i)=>'<i class="'+(i<at?'done':i===at?'on':'')+'"></i>').join('');
   $('.gd-now').innerHTML='<span class="gd-chip">'+who[p[1]]+' · '+(at+1)+' / '+all.length+'</span><h2>'+p[2]+'</h2><p>'+p[6]+'</p>'+button(p)+text(p);
   items.querySelectorAll('button').forEach((b,i)=>{if(i===at)b.setAttribute('aria-current','true');else b.removeAttribute('aria-current')});
   // เลื่อนเฉพาะรายการ ไม่ให้ทั้งหน้ากระโดด
   const on=items.querySelector('[aria-current]');
   if(on){const a=on.getBoundingClientRect(),b=items.getBoundingClientRect();items.scrollBy({left:a.left-b.left-(b.width-a.width)/2,top:a.top-b.top-(b.height-a.height)/2,behavior:'smooth'})}
   for(const d of[1,-1])new Image().src=src(all[(at+d+all.length)%all.length]);
  }
  function build(){
   main.querySelectorAll('[data-filter]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.filter===filter)));
   items.innerHTML=list().map((p,i)=>'<li><button type="button" data-at="'+i+'"><img src="'+src(p,true)+'" alt="" width="216" height="270" loading="lazy"><span><b>'+p[2]+'</b><small>'+who[p[1]]+'</small></span></button></li>').join('');
   items.scrollTo(0,0);show(0);
  }
  const click=e=>{
   const t=e.target.closest('button');if(!t)return;
   if(t.dataset.filter){filter=t.dataset.filter;build()}
   else if(t.dataset.move)show(at+Number(t.dataset.move),Number(t.dataset.move));
   else if(t.dataset.at)show(Number(t.dataset.at),Number(t.dataset.at)<at?-1:1);
   else if(t===card)zoom.showModal();
   else if(t.classList.contains('gd-close'))zoom.close();
   else if(t.hasAttribute('data-welcome'))window.MJWelcome.show();
   else if(t.dataset.try){const page=t.dataset.try,p=list()[at];
    if(page==='accounts')app.accounts('guide');
    else if(role===p[1])app.go(page);
    else app.accounts(page,p[1])}
  };
  const keys=e=>{
   if(e.key!=='ArrowLeft'&&e.key!=='ArrowRight')return;
   if(document.querySelector('dialog[open]:not(.gd-zoom)')||e.target.closest?.('input,textarea,select'))return;
   e.preventDefault();const d=e.key==='ArrowLeft'?-1:1;show(at+d,d);
  };
  let x=0,y=0;
  const down=e=>{x=e.touches[0].clientX;y=e.touches[0].clientY};
  const up=e=>{const dx=e.changedTouches[0].clientX-x;if(Math.abs(dx)>55&&Math.abs(dx)>Math.abs(e.changedTouches[0].clientY-y)){const d=dx<0?1:-1;show(at+d,d)}};
  for(const el of[$('.gd-view'),zoom]){el.addEventListener('touchstart',down,{passive:true});el.addEventListener('touchend',up,{passive:true})}
  zoom.addEventListener('click',e=>{if(e.target===zoom)zoom.close()});
  const wrap=[$('.gd-bar'),box,zoom];wrap.forEach(el=>el.addEventListener('click',click));
  document.addEventListener('keydown',keys);
  build();
  return ()=>{document.removeEventListener('keydown',keys);if(zoom.open)zoom.close()};
 };
})();
