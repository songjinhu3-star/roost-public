document.addEventListener('DOMContentLoaded',()=>{'use strict';const drawer=document.querySelector('#workspace-drawer'),api=async(path,body)=>{const r=await fetch('/api/study-workspace/'+path,body?{method:'POST',headers:{'Content-Type':'application/json','X-Notes-Client':'local'},body:JSON.stringify(body)}:{});const v=await r.json();if(!r.ok)throw Error(v.detail||'저장 실패');return v};const d=document.createElement('dialog');d.className='agent-settings';d.setAttribute('aria-labelledby','agent-pref-title');d.innerHTML='<header><button aria-label="뒤로">←</button><strong id="agent-pref-title"></strong></header><section></section><p role="status"></p>';document.body.append(d);const area=d.querySelector('section'),msg=d.querySelector('p'),title=d.querySelector('strong');let back,p,archive;const wrap=fn=>async()=>{try{msg.textContent='';await fn()}catch(e){msg.textContent=e.message}};function frame(name,parent){area.replaceChildren();title.textContent=name;msg.textContent='';back=parent;area.scrollTop=0}function row(text,state,fn){const b=document.createElement('button');b.className='as-row';const n=document.createElement('span'),v=document.createElement('small');n.textContent=text;v.textContent=state+' ›';b.append(n,v);area.append(b);b.onclick=wrap(fn);return b}function field(name,el){const l=document.createElement('label');l.textContent=name;l.append(el);area.append(l);return el}function appearance(){
  frame('화면 테마',home);
  const select=field('테마',document.createElement('select'));
  for(const [value,label] of [['green','초록 (기본)'],['light','라이트'],['dark','다크']]){
    select.add(new Option(label,value));
  }
  select.value=window.lectureTheme.get();
  select.onchange=()=>window.lectureTheme.set(select.value);
}
function home(){frame('설정',()=>{d.close();drawer.showModal()});row('화면 테마',{green:'초록 (기본)',light:'라이트',dark:'다크'}[window.lectureTheme.get()],appearance);row('프로바이더 관리','연결 · 모델',()=>window.SubscriptionUI.open(wrap(async()=>{p=await api('preferences');await behavior()})));row('⌁　연결된 앱','MCP',connected);row('▤　보관된 채팅','',archives);row('☷　맞춤 설정','',custom);row('작업 표시 · 전송','이 기기',()=>{frame('작업 표시 · 전송',home);window.deskDisplay.settings(area,field)});row('키보드 · 입력','이 기기',()=>{frame('키보드 · 입력',home);const sel=field('메시지 전송 키',document.createElement('select'));sel.add(new Option('Enter로 보내기','enter'));sel.add(new Option('Ctrl / ⌘ + Enter로 보내기','ctrl'));sel.value=window.deskBasics.get('send','enter');sel.onchange=()=>{window.deskBasics.set('send',sel.value);msg.textContent='이 기기에 저장했어요.'};msg.textContent='Shift + Enter: 줄바꿈 · Ctrl / ⌘ + Alt + ,: 설정 열기'})}async function custom(){p=await api('preferences');frame('맞춤 설정',home);row('▤　메모리 요약','',memoryPage);row('☷　행동',p.tone||'기본',behavior)}async function plugins(){const packs=await api('packs');p=await api('preferences');frame('플러그인',custom);const bar=document.createElement('div');bar.className='pack-bar';area.append(bar);function action(parent,text,fn){const b=document.createElement('button');b.type='button';b.textContent=text;b.onclick=wrap(fn);parent.append(b);return b}action(bar,'↻ 새로고침',plugins);action(bar,'＋ 추가',packAdd);function item(name,desc,on,set,remove){const card=document.createElement('div');card.className='pack-card';const icon=document.createElement('span'),box=document.createElement('div'),title=document.createElement('strong'),caption=document.createElement('small'),toggle=document.createElement('input');icon.textContent='✣';title.textContent=name;caption.textContent=desc;box.append(title,caption);toggle.type='checkbox';toggle.setAttribute('role','switch');toggle.setAttribute('aria-label',name+' 사용');toggle.checked=!!on;card.append(icon,box,toggle);area.append(card);toggle.onchange=async()=>{toggle.disabled=true;try{await set(toggle.checked)}catch(e){toggle.checked=!toggle.checked;msg.textContent=e.message}finally{toggle.disabled=false}};if(remove)action(box,'삭제',remove)}const group=s=>{const h=document.createElement('h4');h.textContent=s;area.append(h)};group('Pi 확장 · 에이전트 전용');for(const x of await api('pi-extensions'))item(x.name,x.description,x.enabled,v=>api('pi-extensions',{id:x.id,enabled:v}),async()=>{if(!confirm(x.name+' 플러그인을 삭제할까요? 대화와 학습 자료는 그대로 남아요.'))return;await api('pi-extensions',{id:x.id,action:'remove',confirmed:true});await plugins()});if(packs.length)group('추가한 참고 자료');for(const x of packs)item(x.name,x.id==='wiki'?'설치됨 · 저장한 개념 이름 읽기':`설치됨 · 참고 텍스트 ${x.size}자`,x.enabled,v=>api('packs',{action:'toggle',id:x.id,enabled:v}),async()=>{if(confirm('이 플러그인을 제거할까요?')){await api('packs',{action:'remove',id:x.id});await plugins()}})}
async function packAdd(){const packs=await api('packs');frame('플러그인 추가',plugins);for(const x of await api('pi-extensions/removed'))row(x.name,'다시 추가',async()=>{await api('pi-extensions',{id:x.id,action:'restore'});await plugins()});if(!packs.some(x=>x.id==='wiki'))row('개념 위키','설치',async()=>{await api('packs',{action:'catalog',id:'wiki'});await plugins()});row('참고 파일 가져오기','TXT · MD',()=>{const f=document.createElement('input');f.type='file';f.accept='.txt,.md';f.onchange=wrap(async()=>{const file=f.files[0];if(!file)return;if(file.size>20000)throw Error('참고 파일은 5000자 이내로 선택하세요.');await api('packs',{action:'install',name:file.name,content:await file.text()});await plugins()});f.click()});msg.textContent='추가한 뒤 스위치를 켜면 다음 답변부터 사용해요.'}
async function memoryPage(){const m=await api('memory');frame('메모리 요약',custom);const stamp=document.createElement('small');stamp.textContent=m.updated?'업데이트: '+new Date(m.updated*1000).toLocaleString('ko-KR'):'';area.append(stamp);const article=document.createElement('article');article.className='memory-summary';article.textContent=m.summary||(m.body?'저장한 메모가 있어요. 요약을 만들 수 있어요.':'직접 적은 메모가 아직 없어요.');area.append(article);row('원문 편집','',()=>{frame('메모리 원문',memoryPage);const t=field('다음 대화에서 참고할 내용',document.createElement('textarea'));t.className='large-guide';t.value=m.body;t.maxLength=8000;row('원문 저장','',async()=>{await api('memory',{body:t.value});await memoryPage()})});if(m.body&&!m.summary){const b=row('요약 만들기','ChatGPT 구독',async()=>{b.disabled=true;msg.textContent='저장된 메모를 요약하고 있어요…';try{await api('memory/summary',{});if(d.open&&title.textContent==='메모리 요약')await memoryPage()}finally{b.disabled=false}})}}
async function behavior(){frame('행동',custom);const r=await fetch('/api/study-workspace/models');if(!r.ok)throw Error('모델 목록을 불러올 수 없어요.');const {models}=await r.json();const select=(name,opts,sel)=>{const s=field(name,document.createElement('select'));for(const [v,t] of opts)s.add(new Option(t,v));s.value=sel;return s};const model=select('기본 답변 모델',[['','구독 기본 모델'],...models.map(m=>[m.id,m.providerName+' · '+(m.displayName||m.id)])],p.model),effort=select('기본 사고 수준',[],''),names={minimal:'최소',low:'낮음',medium:'보통',high:'높음',xhigh:'매우 높음'};function levels(v){const m=models.find(x=>model.value?x.id===model.value:x.isDefault);effort.replaceChildren(new Option('모델 기본값',''),...(m?.supportedReasoningEfforts||[]).map(e=>new Option(names[e.reasoningEffort]||e.reasoningEffort,e.reasoningEffort)));effort.value=v}levels(p.effort);model.onchange=()=>levels('');const tone=select('말투',[['','기본'],...['친근하게','간결하게','차분하게'].map(v=>[v,v])],p.tone),guide=field('직접 작성한 지침',document.createElement('textarea'));guide.maxLength=3000;guide.rows=4;guide.className='wide-guide';guide.parentElement.classList.add('wide-guide-field');guide.value=p.guide;const b=row('저장','',async()=>{p=await api('preferences',{tone:tone.value,guide:guide.value,model:model.value,effort:effort.value});window.deskExtras.prefModel(p.model,p.effort);await custom();msg.textContent='저장했어요.'});b.classList.add('as-save')}
async function connected(){const apps=await api('mcp');frame('연결된 앱',home);row('＋ 공식 MCP 주소 추가','',async()=>{frame('공식 서버 연결',connected);const url=field('공식 MCP 주소',document.createElement('input'));url.type='url';url.placeholder=apps[0].url;for(const x of apps)row(x.name,'주소 선택',()=>{url.value=x.url});const go=row('연결하고 도구 확인','',async()=>{go.disabled=true;try{await api('mcp',{action:'connect',url:url.value.trim().replace(/\/$/,'')});await connected()}finally{go.disabled=false}})});for(const x of apps.filter(x=>x.connected))row(x.name,'연결됨',()=>detail(x));if(!apps.some(x=>x.connected))msg.textContent='연결된 서버가 없어요. 공식 주소를 추가하세요.'}function detail(x){frame(x.name,connected);for(const t of x.tools){const b=row(t.name,t.allowed?'읽기':'미지원',()=>inputTool(x,t));b.disabled=!t.allowed}row('연결 해제','',async()=>{await api('mcp',{action:'disconnect',url:x.url});await connected()})}function inputTool(x,t){frame(t.name,()=>detail(x));const fields=[];for(const [k,v] of Object.entries(t.schema.properties||{})){const i=field(k+(t.schema.required?.includes(k)?' *':''),document.createElement('input'));i.type=v.type==='integer'?'number':'text';fields.push([k,i,v.type])}msg.textContent=x.name+'에 아래 입력값만 전달해요. 강의자료나 대화는 보내지 않아요.';const run=row('조회','',async()=>{const args={};for(const [k,i,type] of fields)if(i.value.trim())args[k]=type==='integer'?Number(i.value):i.value.trim();run.disabled=true;try{const v=await api('mcp',{action:'call',url:x.url,tool:t.name,args});frame('조회 결과',()=>inputTool(x,t));const a=document.createElement('article');a.className='memory-summary';a.textContent=v.text||'결과 없음';area.append(a);if(v.text)row('현재 질문에 첨부','',()=>{const f=document.querySelector('.desk-tools input[type=file]'),dt=new DataTransfer();if(f.files.length>=12)throw Error('첨부는 12개까지예요.');for(const file of f.files)dt.items.add(file);dt.items.add(new File([x.url+' · '+t.name+'\n'+v.text],x.name+' 검색 결과.txt',{type:'text/plain'}));f.files=dt.files;f.dispatchEvent(new Event('change'));d.close();document.querySelector('.desk-compose textarea').focus()})}finally{run.disabled=false}})}
async function archives(){archive=await api('archive');frame('보관된 채팅',home);if(!archive.length)msg.textContent='보관된 채팅이 없어요.';for(const t of archive)row(t.title.slice(0,65),'',async()=>{const ts=await api('archive/read',t);frame('보관된 대화',archives);row('최근 대화로 복원','',async()=>{if(window.deskUI.busy({project:t.project,thread:t.thread}))throw Error('답변이 끝난 뒤 복원하세요.');await api('archive',{project:t.project,thread:t.thread,archived:false});await window.deskExtras.sync();await archives()});for(const x of ts)for(const [who,txt] of [['나',x.question],['에이전트',x.answer]]){const a=document.createElement('article'),n=document.createElement('strong'),v=document.createElement('p');n.textContent=who;v.textContent=txt;a.append(n,v);area.append(a)}})}d.querySelector('header button').onclick=wrap(()=>back());d.oncancel=e=>{e.preventDefault();wrap(()=>back())()};drawer.querySelector('[data-settings]').onclick=()=>{drawer.close();home();d.showModal()};const sel=drawer.querySelector('[data-chat]'),ct=sel.parentElement,list=document.createElement('div'),note=document.createElement('small');ct.style.display='none';list.className='sidebar-threads';list.setAttribute('aria-label','최근 대화');note.setAttribute('role','status');ct.after(list,note);let meta=new Map(),order=[],loaded='',dragging=null;async function loadOrder(){const {project}=window.deskExtras.current();try{const [v,names,view]=await Promise.all(['thread-order/','thread-meta/','folder-view/'].map(k=>api(k+encodeURIComponent(project))));if(window.deskExtras.current().project===project){wsView.set(view);meta=new Map(names.map(x=>[x.thread,x]));order=v;loaded=project;paint()}}catch(e){note.textContent=e.message}}const options=window.sidebarActions;function items(){const m=new Map(window.deskExtras.threads().filter(([key])=>!window.botSidebar?.title(key)));return [...Array.from(m.keys()).filter(k=>!order.includes(k)),...order.filter(k=>m.has(k))].sort((a,b)=>(meta.get(b)?.pinned||0)-(meta.get(a)?.pinned||0)).map(k=>[k,meta.get(k)?.title||m.get(k)])}async function move(project,thread,to){const ids=items().map(x=>x[0]),at=ids.indexOf(thread);if(at<0||to<0||to>=ids.length||at===to)return;ids.splice(at,1);ids.splice(to,0,thread);try{await api('thread-order/'+encodeURIComponent(project),{ids});order=ids;paint()}catch(e){note.textContent=e.message}}function menu(project,thread,title,event){
  const anchor=[...list.querySelectorAll('[data-thread]')].find(r=>r.dataset.thread===thread);
  if(!anchor)return;
  async function update(body){
    if(window.deskUI.busy({project,thread}))throw Error('답변이 끝난 뒤 변경하세요.');
    await api('thread-meta/'+encodeURIComponent(project),{thread,...body});
    if(body.action==='delete')await window.deskExtras.sync();
    await loadOrder();
  }
  options.show(anchor,event,{project,id:thread,kind:'thread',title,pinned:!!meta.get(thread)?.pinned,
    rename:title=>update({action:'rename',title}),pin:pinned=>update({action:'pin',pinned}),
    archive:async()=>{if(window.deskUI.busy({project,thread}))throw Error('답변이 끝난 뒤 보관하세요.');await api('archive',{project,thread,archived:true});await window.deskExtras.sync();await loadOrder();},
    remove:()=>update({action:'delete',confirmed:true}),refresh:paint});
}
// DSH touch order, adapted only to mount its ghost inside the open modal drawer.
function installBotTouchOrder(list, getActions, env = globalThis) {
  const doc = list.ownerDocument;
  const win = doc.defaultView;
  const now = () => env.performance.now();
  const HOLD = 450, DISTANCE = 10;
  let gesture = null, frame = 0, momentumFrame = 0, suppressUntil = 0, explicitTap = false;
  const stopMomentum = () => { win.cancelAnimationFrame(momentumFrame); momentumFrame = 0; };
  const momentum = (velocity) => {
    stopMomentum();
    let speed = Math.max(-2.5, Math.min(2.5, velocity)), at = now();
    const step = () => {
      const time = now(), dt = Math.min(32, Math.max(1, time - at)); at = time;
      const before = list.scrollTop;
      list.scrollTop += speed * dt;
      speed *= Math.pow(.92, dt / 16);
      if (Math.abs(speed) > .02 && Math.abs(list.scrollTop - before) > .1 && list.isConnected) momentumFrame = win.requestAnimationFrame(step);
      else momentumFrame = 0;
    };
    if (Math.abs(speed) > .02) momentumFrame = win.requestAnimationFrame(step);
  };
  const clearMarks = () => {
    for (const node of list.querySelectorAll('[data-order-drop]')) node.removeAttribute('data-order-drop');
  };
  const sourceAt = (target) => {
    if (!(target instanceof win.Element)) return null;
    if (target.closest('input,textarea,select,[contenteditable=true],.bt-section-mobile-menu')) return null;
    const row = target.closest('[data-manual-order-id]');
    if (row && list.contains(row)) return { node: row, kind: 'bot', id: row.dataset.manualOrderId };
    const section = target.closest('.bt-section-header[data-bot-section]');
    return section?.dataset.botSection && list.contains(section) ? { node: section, kind: 'section', id: section.dataset.botSection } : null;
  };
  const pointFrom = (touches, id) => [...touches].find((touch) => touch.identifier === id);
  const dropAt = (x, y) => {
    const g = gesture;
    if (!g?.dragging || !g.node.isConnected) return null;
    const bounds = list.getBoundingClientRect();
    if (x < Math.max(0, bounds.left) || x > Math.min(win.innerWidth, bounds.right) || y < Math.max(0, bounds.top) || y > Math.min(win.innerHeight, bounds.bottom)) return null;
    const hit = doc.elementFromPoint(x, y);
    const node = hit?.closest(g.kind === 'section' ? '.bt-section-header[data-bot-section]' : '[data-manual-order-id],[data-bot-section]');
    if (!node || !list.contains(node)) { const rows=[...list.querySelectorAll('[data-manual-order-id]')],last=rows.at(-1); if(last&&last.dataset.manualOrderId!==g.id&&y>=last.getBoundingClientRect().bottom)return {node:last,target:last.dataset.manualOrderId,after:true}; return null; }
    const section = node.dataset.botSection;
    if (g.kind === 'section' ? section === g.id : node.dataset.manualOrderId === g.id) return null;
    const rect = node.getBoundingClientRect();
    return { node, section, target: node.dataset.manualOrderId, after: y >= rect.top + rect.height / 2 };
  };
  const paint = () => {
    const g = gesture;
    if (!g?.dragging) return;
    g.ghost.style.transform = `translate3d(${Math.max(0, Math.min(win.innerWidth - g.width, g.x - g.offsetX))}px,${g.y - g.offsetY}px,0)`;
    clearMarks();
    const target = dropAt(g.x, g.y);
    if (target) target.node.dataset.orderDrop = g.kind === 'bot' && target.section !== undefined ? 'section' : target.after ? 'after' : 'before';
  };
  const tick = () => {
    const g = gesture;
    if (!g?.dragging) return;
    if (!g.node.isConnected) { finish(false); return; }
    const bounds = list.getBoundingClientRect();
    const top = Math.max(0, bounds.top), bottom = Math.min(win.innerHeight, bounds.bottom);
    if (g.x >= bounds.left && g.x <= bounds.right && g.y >= top && g.y <= bottom) {
      if (g.y < top + 40) list.scrollTop -= Math.max(2, Math.ceil((top + 40 - g.y) / 3));
      else if (g.y > bottom - 40) list.scrollTop += Math.max(2, Math.ceil((g.y - bottom + 40) / 3));
    }
    paint();
    frame = win.requestAnimationFrame(tick);
  };
  const finish = (commit) => {
    const g = gesture;
    if (!g) return;
    const target = commit && g.dragging ? dropAt(g.x, g.y) : null;
    gesture = null;
    win.clearTimeout(g.holdTimer);
    g.node.removeAttribute('data-touch-order-pressed');
    g.node.draggable = g.wasDraggable;
    win.cancelAnimationFrame(frame); frame = 0;
    g.ghost?.remove();
    g.node.removeAttribute('data-touch-order-moving');
    if (g.dragging) { suppressUntil = now() + 700; clearMarks(); doc.body.removeAttribute('data-bt-touch-order'); }
    if (target) {
      const action = g.kind === 'section'
        ? { type: 'sectionReorder', source: g.id, target: target.section, after: target.after }
        : { type: 'move', source: g.id, target: target.target, section: target.section, after: target.after };
      getActions().dispatch(action);
    }
  };
  const startDrag = () => {
    const g = gesture;
    const rect = g.node.getBoundingClientRect();
    win.clearTimeout(g.holdTimer);
    g.dragging = true;
    g.width = rect.width;
    g.offsetX = g.startX - rect.left;
    g.offsetY = g.startY - rect.top;
    g.ghost = g.node.cloneNode(true);
    g.ghost.classList.add('bt-touch-order-ghost');
    g.ghost.removeAttribute('id');
    for (const child of g.ghost.querySelectorAll('[id]')) child.removeAttribute('id');
    for (const attribute of ['data-manual-order-id','data-bot-id','data-room-id','data-agent-id','data-bot-section','draggable','data-touch-order-pressed']) g.ghost.removeAttribute(attribute);
    g.ghost.setAttribute('aria-hidden', 'true');
    g.ghost.inert = true;
    g.ghost.style.width = `${rect.width}px`;
    g.node.dataset.touchOrderMoving = 'true';
    doc.body.dataset.btTouchOrder = 'true';
    getActions().closeMenu?.();
    win.dispatchEvent(new win.Event('ds-bot-touch-order-start'));
    drawer.appendChild(g.ghost);
    win.getSelection()?.removeAllRanges();
    paint();
    frame = win.requestAnimationFrame(tick);
  };
  const openHeldMenu = (g) => {
    if (gesture !== g || g.dragging || g.scrolling || !g.node.isConnected) return;
    g.armed = true;
    g.openingMenu = true;
    // Reuse the existing row/header React context-menu handler, not a new options UI.
    try { g.node.dispatchEvent(new win.MouseEvent('contextmenu', { bubbles:true, cancelable:true, clientX:g.startX, clientY:g.startY, button:2 })); }
    finally { g.openingMenu = false; }
  };
  const start = (event) => {
    stopMomentum();
    if (event.touches.length !== 1 || gesture) { finish(false); return; }
    const source = sourceAt(event.target);
    if (!source || !event.cancelable) return;
    // Own this touch sequence before Android can start a native drag/callout and cancel it.
    // Quick swipes are scrolled below; taps and the original menu are preserved explicitly.
    event.preventDefault();
    const touch = event.touches[0], at = now();
    const g = gesture = { ...source, identifier: touch.identifier, at, startX: touch.clientX, startY: touch.clientY, x: touch.clientX, y: touch.clientY, lastY:touch.clientY, lastAt:at, velocity:0, dragging:false, scrolling:false, armed:false, wasDraggable:source.node.draggable };
    source.node.dataset.touchOrderPressed = 'true';
    source.node.draggable = false;
    g.holdTimer = win.setTimeout(() => openHeldMenu(g), HOLD);
  };
  const move = (event) => {
    if (!gesture) return;
    if (event.touches.length !== 1) { finish(false); return; }
    const g = gesture, touch = pointFrom(event.touches, g.identifier);
    if (!touch) { finish(false); return; }
    if (event.cancelable) event.preventDefault();
    const at = now(), dy = g.lastY - touch.clientY, dt = Math.max(1, at - g.lastAt);
    g.x = touch.clientX; g.y = touch.clientY;
    if (!g.dragging && !g.scrolling && Math.hypot(g.x - g.startX, g.y - g.startY) >= DISTANCE) {
      if (g.armed || at - g.at >= HOLD) startDrag();
      else { g.scrolling = true; win.clearTimeout(g.holdTimer); }
    }
    if (g.scrolling) {
      list.scrollTop += dy;
      g.velocity = g.velocity * .3 + Math.max(-3, Math.min(3, dy / dt)) * .7;
    }
    g.lastY = g.y; g.lastAt = at;
    if (g.dragging) paint();
  };
  const end = (event) => {
    const g = gesture;
    if (!g) return;
    const touch = pointFrom(event.changedTouches, g.identifier);
    if (!touch) return;
    if (event.cancelable) event.preventDefault();
    g.x = touch.clientX; g.y = touch.clientY;
    const tapped = !g.dragging && !g.scrolling && !g.armed && now() - g.at < HOLD;
    // A short quiet gap before release stops old velocity from producing a late fling.
    const velocity = g.scrolling && now() - g.lastAt < 80 ? g.velocity : 0;
    if (!g.dragging && !g.scrolling && !g.armed && now() - g.at >= HOLD) openHeldMenu(g);
    finish(g.dragging);
    if (velocity) momentum(velocity);
    if (tapped && g.node.isConnected) {
      explicitTap = true;
      try { g.node.click(); } finally { explicitTap = false; }
    }
  };
  const cancel = () => { stopMomentum(); finish(false); };
  const multiStart = (event) => {
    if (list.contains(event.target)) stopMomentum();
    if (event.touches.length > 1) cancel();
  };
  const context = (event) => {
    if (gesture && (gesture.node === event.target || gesture.node.contains(event.target))) {
      if (gesture.openingMenu) return;
      // Only our deliberate long-hold event opens the menu during a touch sequence.
      event.preventDefault(); event.stopImmediatePropagation(); return;
    }
    if (gesture?.dragging || now() < suppressUntil && list.contains(event.target)) { event.preventDefault(); event.stopImmediatePropagation(); }
  };
  const click = (event) => {
    if (!explicitTap && (gesture || now() < suppressUntil) && list.contains(event.target)) { event.preventDefault(); event.stopImmediatePropagation(); }
  };
  const nativeDrag = (event) => {
    // Some Android browsers emit HTML dragstart during a touch hold.
    // Keep the touch gesture under this controller, leave mouse dragging alone.
    if (gesture) { event.preventDefault(); event.stopImmediatePropagation(); }
  };
  const scroll = () => { if (gesture && !gesture.dragging && !gesture.scrolling) cancel(); };
  const visibility = () => { if (doc.hidden) cancel(); };
  list.addEventListener('touchstart', start, { passive:false });
  list.addEventListener('scroll', scroll, { passive:true });
  doc.addEventListener('touchstart', multiStart, { capture:true, passive:true });
  doc.addEventListener('touchmove', move, { capture:true, passive:false });
  doc.addEventListener('touchend', end, { capture:true, passive:false });
  doc.addEventListener('touchcancel', cancel, true);
  doc.addEventListener('contextmenu', context, true);
  doc.addEventListener('click', click, true);
  doc.addEventListener('dragstart', nativeDrag, true);
  doc.addEventListener('visibilitychange', visibility);
  win.addEventListener('blur', cancel);
  return () => {
    cancel();
    list.removeEventListener('touchstart', start);
    list.removeEventListener('scroll', scroll);
    doc.removeEventListener('touchstart', multiStart, true);
    doc.removeEventListener('touchmove', move, true);
    doc.removeEventListener('touchend', end, true);
    doc.removeEventListener('touchcancel', cancel, true);
    doc.removeEventListener('contextmenu', context, true);
    doc.removeEventListener('click', click, true);
    doc.removeEventListener('dragstart', nativeDrag, true);
    doc.removeEventListener('visibilitychange', visibility);
    win.removeEventListener('blur', cancel);
  };
}
installBotTouchOrder(list.closest('.desk-library'),()=>({closeMenu:()=>options.close(),dispatch:async action=>{if(action.type!=='move')return;const ids=items().map(x=>x[0]),remaining=ids.filter(x=>x!==action.source);const i=remaining.indexOf(action.target);if(i<0)return;if(!!meta.get(action.source)?.pinned!==!!meta.get(action.target)?.pinned){try{const pinned=!!meta.get(action.target)?.pinned;await api('thread-meta/'+encodeURIComponent(window.deskExtras.current().project),{action:'pin',thread:action.source,pinned});const previous=meta.get(action.source)||{};await move(window.deskExtras.current().project,action.source,i+Number(action.after));meta.set(action.source,{...previous,pinned});paint()}catch(e){note.textContent=e.message}return}move(window.deskExtras.current().project,action.source,i+Number(action.after))}}));
const scopeSelect=drawer.querySelector('[data-slot] select');scopeSelect.closest('label').style.display='none';const folderKey='study.sidebar.closedCourses.v1';const closed=new Set();try{const saved=JSON.parse(localStorage.getItem(folderKey)||'[]');if(Array.isArray(saved))for(const id of saved)if(typeof id==='string')closed.add(id)}catch{}function saveFolders(){try{localStorage.setItem(folderKey,JSON.stringify([...closed]))}catch{}}new MutationObserver(()=>{scopeSelect.value=window.deskExtras.courseOf(window.deskExtras.current().thread);paint()}).observe(scopeSelect,{childList:true});function controls(label,key){const tools=document.createElement('div'),input=document.createElement('input');tools.className='tree-tools';input.type='search';input.hidden=true;input.className='tree-search';input.placeholder=label+' 대화 검색';input.setAttribute('aria-label',input.placeholder);const ui={tools,input,key,filter:null};function button(name,path,fn){const b=document.createElement('button');b.type='button';b.title=name;b.setAttribute('aria-label',name);b.innerHTML='<svg viewBox="0 0 24 24" aria-hidden="true"><path d="'+path+'"/></svg>';b.onclick=fn;tools.append(b);return b}const searchButton=button(input.placeholder,'M16 16l5 5M18 10a8 8 0 1 1-16 0 8 8 0 0 1 16 0',()=>{input.hidden=!input.hidden;searchButton.setAttribute('aria-expanded',String(!input.hidden));if(input.hidden){input.value='';ui.filter?.()}else{if(closed.delete(key)){saveFolders();paint()}input.focus()}});ui.fold=()=>{if(closed.has(key))closed.delete(key);else{closed.add(key);input.hidden=true;input.value='';searchButton.setAttribute('aria-expanded','false')}saveFolders();paint()};searchButton.innerHTML=wsIcons['search-outline'];ui.foldButton=button(label+' 보기 옵션','',()=>wsView.options(key,paint));ui.foldButton.innerHTML=wsIcons['sliders-two-outline'];input.oninput=()=>ui.filter?.();return ui}const workUI=controls('워크스페이스','@workspace');
const categoryButtonStyle='text-align:left;font-weight:700;padding:4px 6px;background:none;border:0;min-height:var(--tree-action-height,30px)';
function paint(){list.replaceChildren();const {project,thread:current}=window.deskExtras.current();if(loaded!==project){loadOrder();return}const grouped=items();const category=(label)=>{const group=document.createElement('section'),bar=document.createElement('div'),children=document.createElement('div');group.className='tree-group';bar.className='tree-bar';group.setAttribute('aria-label',label);bar.style.cssText='display:flex;align-items:center';children.className='sidebar-threads';children.style.cssText='padding-inline-start:14px;margin-top:0';group.append(bar,children);list.append(group);return {bar,children}};const work=category('워크스페이스');
const key='@workspace',toggle=document.createElement('button'),plus=document.createElement('button'),body=document.createElement('section');
toggle.type='button';
toggle.setAttribute('aria-expanded',String(!closed.has(key)));
body.className='thread-section-body';
body.hidden=closed.has(key);
toggle.textContent='워크스페이스';toggle.style.cssText=categoryButtonStyle;plus.style.cssText='margin-left:auto;background:none;border:0;min-height:var(--tree-action-height,30px)';toggle.onclick=workUI.fold;plus.innerHTML=wsIcons['project-add-outline'];plus.setAttribute('aria-label','작업 폴더 추가');plus.title='작업 폴더 추가';plus.className='ws-folder-add';plus.onclick=()=>wsView.picker(project,loadOrder);work.bar.append(toggle,workUI.tools,plus);work.bar.after(workUI.input);work.children.append(body)

for(const [thread,title] of grouped){const row=document.createElement('div'),open=document.createElement('button');open.textContent=title;open.title=title;if(meta.get(thread)?.pinned){const pin=document.createElement('span');pin.textContent='📌';pin.style.cssText='font-size:14px;margin-right:7px';pin.setAttribute('aria-hidden','true');open.prepend(pin);open.setAttribute('aria-label','고정된 대화: '+title)}open.setAttribute('aria-current',String(thread===current));open.setAttribute('aria-haspopup','dialog');open.style.cssText='font-size:inherit;color:inherit;touch-action:none;user-select:none;-webkit-touch-callout:none';let timer,x,y,held=false;const clear=()=>clearTimeout(timer);function show(event){clear();held=true;menu(project,thread,title,event)}open.onpointerdown=e=>{if(e.pointerType==='touch')return;clear();held=false;if(e.button!==0)return;x=e.clientX;y=e.clientY;timer=setTimeout(show,520)};open.onpointermove=e=>{if(Math.hypot(x-e.clientX,y-e.clientY)>9)clear()};open.onpointercancel=open.onpointerup=open.onpointerleave=clear;open.oncontextmenu=e=>{e.preventDefault();show(e)};open.onkeydown=e=>{if(e.key==='ContextMenu'||(e.shiftKey&&e.key==='F10')){e.preventDefault();show()}};open.onclick=e=>{if(held&&e.detail){held=false;return}if(options.open)return;if(window.deskUI.reading())return;note.textContent='';options.read(project,'thread',thread);sel.value=thread;sel.dispatchEvent(new Event('change'))};row.dataset.thread=thread;options.decorate(row,project,'thread',thread);open.dataset.manualOrderId=thread;open.draggable=true;open.ondragstart=e=>{clear();dragging=thread;e.dataTransfer.setData('text/plain',thread)};open.ondragend=()=>dragging=null;row.ondragover=e=>{if(dragging)e.preventDefault()};row.ondrop=async e=>{e.preventDefault();const k=dragging;dragging=null;if(!k)return;try{await move(project,k,items().findIndex(x=>x[0]===thread))}catch(err){note.textContent=err.message}};row.append(open);body.append(row)}const empty=document.createElement('small');
empty.textContent='일치하는 대화가 없어요.';
work.children.append(empty);
wsView.decorate({work,body,workUI,project,paint,reload:loadOrder});options.group(list);
}drawer.addEventListener('fork-created',loadOrder);drawer.addEventListener('threadlist',paint);paint();});
