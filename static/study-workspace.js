(()=>{
  'use strict';
  const pane=document.createElement('section');
  pane.id='study-desk';
  pane.hidden=true;
  pane.setAttribute('aria-label','에이전트');
  pane.innerHTML=`<div class="desk-wrap"><div class="desk-heading"><small>에이전트</small><button type="button" id="desk-new">새 대화</button></div><div class="desk-thread" role="log" aria-live="polite"></div><form class="desk-compose"><textarea maxlength="3000" rows="1" aria-label="학습 질문" placeholder="공부할 내용이나 궁금한 점을 적어 주세요"></textarea><footer><select aria-label="자료 검색 범위"><option value="">전체 과목</option></select><button class="primary" aria-label="질문 보내기"><svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 19V5m-6 6 6-6 6 6"/></svg></button></footer></form><div class="desk-hints"><button>30분 공부 계획 세우기</button><button>강의 개념 비교하기</button></div><small class="desk-status" role="status"></small></div>`;
  document.body.append(pane);
  const $=s=>pane.querySelector(s),form=$('form'),box=$('textarea'),thread=$('.desk-thread'),status=$('.desk-status');
  function focusChatOnOpen(){
    if(matchMedia('(pointer: fine) and (hover: hover)').matches)box.focus();
    else if(document.activeElement===box)box.blur();
  }
  window.deskUI={focusChatOnOpen,busy:isBusy,reading:()=>reading,restore(turns,keepComposer=false){
    if(!keepComposer)window.deskQuote?.clear();
    thread.replaceChildren();
    pane.classList.remove('has-turn');
    if(!keepComposer){box.value='';window.deskBasics?.restore()}
    for(const t of turns){
      add('user',t.question);
      window.sentPics?.restore(thread.lastElementChild,t,window.deskExtras.current());
      add('assistant',t.answer);
      window.deskCitations?.(thread.lastElementChild,t.refs);
      window.deskBasics?.steps(thread.lastElementChild,t);
      bindClassroomJobs(thread.lastElementChild,t);
    }
    const active = currentRun();
    if(active?.node){
      thread.append(active.user,active.node);
      pane.classList.add('has-turn')
    }
    status.textContent='';
    controls()
  }};
  function route(){
    const bots = location.hash === '#bots';
    const frame = document.getElementById('classroom-frame');
    const fullClassroom = location.hash === '#classroom';
    document.body.classList.toggle('in-classroom', fullClassroom);
    if (fullClassroom || location.hash === '#split') {
      const params = new URLSearchParams({split:'1'});
      const job = fullClassroom && history.state?.classroomJob;
      if (job) {
        params.set('course',job.course);
        params.set('job',job.job);
      }
      const src = '/classroom?' + params;
      if (frame.getAttribute('src') !== src) frame.src = src;
    } else frame.removeAttribute('src');

    if (!['#agent','#space','#bots','#classroom','#harness','#split'].includes(location.hash)) {
      history.replaceState(history.state, '', location.pathname + location.search + '#agent');
    }
    const split=location.hash==='#split',on=split||location.hash==='#agent';
    document.body.classList.toggle('study-split',split);
    const desktop = location.hash === '#space';
    document.getElementById('space-desktop').hidden = !desktop;
    document.body.classList.toggle('in-space', desktop);
    const classroom = location.hash === '#classroom' || split;
    document.querySelector('.shell').hidden = !classroom;
    const harness = location.hash === '#harness';
    document.body.classList.toggle('in-harness', harness);
    const appName = document.querySelector('.space-app-name');
    appName.textContent = harness ? '하네스 관리' : '강의실';
    appName.hidden = !(classroom || harness);
    document.title = bots ? '봇 · Roost' : desktop ? '스페이스 · Roost' : harness ? '하네스 관리 · Roost' : classroom ? '강의실 · Roost' : 'Roost';
    pane.hidden=!(on || bots);
    document.body.classList.toggle('in-study-desk',on || bots);
    document.querySelectorAll('.workspace-switch a').forEach(a=>a.setAttribute('aria-current',(a.hash===location.hash)?'page':'false'));
  }
  window.addEventListener('hashchange',route);
  route();
  function add(role,text){
    const e=document.createElement('div');
    e.className='desk-'+role;
    e.textContent=text;
    thread.append(e);
    pane.classList.add('has-turn');
    thread.scrollTop=thread.scrollHeight;
  }
  pane.querySelectorAll('.desk-hints button').forEach((b,i)=>b.onclick=()=>{
    box.value=i?'비교하고 싶은 두 개념: ':'오늘 30분 동안 공부할 순서를 추천해 줘. 공부할 범위는 ';
    box.focus()
  });
  $('#desk-new').onclick=()=>{
    if(reading)return;
    thread.replaceChildren();
    box.value='';
    status.textContent='';
    pane.classList.remove('has-turn');
    focusChatOnOpen()
  };
  let alternate=false;
  document.addEventListener('desk-display-change',()=>controls());
  box.onkeydown=e=>{
    if(window.deskBasics?.enter(e)){
      e.preventDefault();
      alternate=!!(e.ctrlKey||e.metaKey)&&window.deskBasics.get('send','enter')==='enter';
      try{
        form.requestSubmit()
      }finally{
        alternate=false
      }
    }
  };
  const queue=[],tray=document.createElement('section'),send=form.querySelector('footer>button.primary'),arrow=send.querySelector('svg');
  tray.className='desk-queue';
  form.before(tray);
  const activeRuns = new Map();
  let reading = false;
  const chatKey = ({project, thread}) => JSON.stringify([project, thread]);
  const currentOwner = () => window.deskExtras?.current();
  function currentRun() {
    const owner = currentOwner();
    return owner && activeRuns.get(chatKey(owner));
  }
  function queuedFor(owner) {
    const key = chatKey(owner);
    return queue.filter(item => chatKey(item.body) === key);
  }
  function isBusy(owner = currentOwner()) {
    if (reading) return true;
    return !!owner && (activeRuns.has(chatKey(owner)) || queuedFor(owner).length > 0 ||
      savedQuestions().some(item => !item.recover && chatKey(item) === chatKey(owner)));
  }
  function here(x){
    const c=window.deskExtras?.current();
    return !!(x&&c&&x.body.project===c.project&&x.body.thread===c.thread)
  }
  const uid=()=>crypto.randomUUID(),pause=ms=>new Promise(r=>setTimeout(r,ms));
  async function call(key,b,suffix=''){
    const init=b===undefined?{cache:'no-store'}:{method:'POST',headers:{'Content-Type':'application/json','X-Notes-Client':'local'},body:JSON.stringify(b)};
    const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),b===undefined?12000:90000);
    try{const r=await fetch('/api/study-workspace/runs/'+key+suffix,{...init,signal:controller.signal});
    if(!r.ok){
      const e=Error((await r.json().catch(()=>({}))).detail||'연결 실패');
      e.code=r.status;
      throw e
    }
    const run=await r.json();
    if(typeof run.stage==='string')run.stage=run.stage.replace(/^Pi가\s+/i,'');
    return run}finally{clearTimeout(timer)}
  }
  const pendingKey = 'lecture-pending-questions:v1';
  function savedQuestions() {
    try{const v=JSON.parse(sessionStorage.getItem(pendingKey) || '[]');return Array.isArray(v)?v.filter(i=>i&&typeof i.key==='string'&&Array.isArray(i.files)):[]}catch{return []}
  }
  function forgetQuestion(key) {
    const rest = savedQuestions().filter(item => item.key !== key);
    sessionStorage.setItem(pendingKey, JSON.stringify(rest));
  }
  function rememberQuestion(item) {
    const saved = savedQuestions().filter(entry => entry.key !== item.key);
    saved.push({key:item.key, q:item.q, project:item.body.project, thread:item.body.thread,
    course:item.body.course, started:Date.now(), files:item.files.map(file => file.name)});
    sessionStorage.setItem(pendingKey, JSON.stringify(saved));
  }
  window.deskUI.pending=savedQuestions;
  function updateRecord(key,patch){const items=savedQuestions();const i=items.find(x=>x.key===key);if(i)Object.assign(i,patch);sessionStorage.setItem(pendingKey,JSON.stringify(items))}
  const watchers=new Map();
  function markAccepted(x){
    updateRecord(x.key,{accepted:true,recover:false});
  }
  function restored(){return [...watchers.values()].find(w=>here(w)&&!w.item.recover)}
  function showRun(w){
    if(!here(w))return;
    if(!w.user){w.user=document.createElement('div');w.user.className='desk-user';w.user.textContent=w.item.q;
      w.node=document.createElement('div');w.node.className='desk-assistant desk-progress'}
    if(!thread.contains(w.node))thread.append(w.user,w.node);
    pane.classList.add('has-turn');w.line.hidden=true;
    window.deskDisplay.live(w.node,w,w.stopping?'답변 중지 중':w.text);
  }
  function bindClassroomJobs(node, result) {
    for (const item of result.trace?.classroom_jobs ?? []) {
      const label = {notes:'필기',examples:'예제',summary:'요약'}[item.kind];
      if (!label) continue;
      const button = document.createElement('button');
      button.type = 'button';
      button.textContent = '강의실에서 ' + label + ' 열기';
      button.onclick = async () => {
        button.disabled = true;
        try {
          history.pushState({classroomJob:{course:item.course,job:item.job}}, '', '#classroom');
          window.dispatchEvent(new HashChangeEvent('hashchange'));
        } catch (error) { status.textContent = error.message; }
        finally { button.disabled = false; }
      };
      (node.querySelector('.desk-answer-actions') ?? node).append(button);
    }
  }
  function applyPanels(key, owner, result) {
    if (!here({body:owner}) || location.hash !== '#agent') return;
    deliverPanels(key,result);
  }
  function deliverPanels(key,result) {
    const events = result.panels?.length ? result.panels :
      (result.browser_url ? [{sequence:1,panel:'browser',url:result.browser_url}] : []);
    if (!events.length) return;
    const storageKey = 'lecture-panel-sequence:' + key;
    let seen = Number(sessionStorage.getItem(storageKey)) || 0;
    for (const event of events) {
      if (event.sequence <= seen) continue;
      if (event.panel === 'terminal') {
        if (window.chrome?.webview && !window.workspaceTerminals?.available) window.chrome.webview.postMessage('terminal:');
        else window.deskOpenWorkTab('term');
      } else if (event.panel === 'web-action') {
        window.deskWebAction(event);
      } else if (event.panel === 'browser') {
        window.deskOpenWorkTab('web',event.url || undefined);
      }
      seen = event.sequence;
      sessionStorage.setItem(storageKey, String(seen));
    }
  }
  window.deskDeliverPanels = deliverPanels;
  function monitor(item,line){
    let w=watchers.get(item.key);
    if(w){w.line=line;line.textContent=w.text;if(w.running)showRun(w);return}
    w={line,item,body:item,steps:item.steps||[],text:'기존 답변 확인 중…'};watchers.set(item.key,w);line.textContent=w.text;
    (async()=>{let failures=0;
      const current=()=>here({body:item})&&savedQuestions().some(i=>i.key===item.key);
      try{while(current()){
        try{const v=await call(item.key);if(!current())break;
          applyPanels(item.key,item,v);
          if(['running','waiting','queued'].includes(v.state)){w.running=true;w.text=v.stage||'접수된 답변 생성 중…';window.deskBasics?.stage(w,v.stage);showRun(w);actionButton();failures=0;await pause(1000);continue}
          w.running=false;
          if(v.state==='done'){
            if(window.deskExtras.latestTurn(item.thread)<v.turn_id)await window.deskExtras.sync(item);
            if(!current())break;
          }else updateRecord(item.key,{recover:true,reason:v.error||'완료 여부를 확인하지 못했어요.'});
          if(v.state==='done')forgetQuestion(item.key);controls();pump();break;
        }catch(e){if(!current())break;
          if(e.code===404){status.textContent='서버에 기존 요청이 없어요. 자동 재전송하지 않았어요.';updateRecord(item.key,{recover:true,reason:'서버에 접수된 요청이 없어요.'});controls();pump();break}
          w.text='연결 끊김 · 기존 요청만 다시 확인해요.';w.line.textContent=w.text;
          await pause(Math.min(15000,1000*2**Math.min(++failures,4)));
        }
      }}finally{watchers.delete(item.key);w.user?.remove();w.node?.remove();if(!thread.childElementCount)pane.classList.remove('has-turn');actionButton()}
    })();
  }
  function showRecovered() {
    const owner = window.deskExtras?.current();
    if (!owner) return;
    for (const item of savedQuestions()) {
      if (item.thread !== owner.thread || item.project !== owner.project ||
      activeRuns.get(chatKey(owner))?.key === item.key || queue.some(q => q.key === item.key)) continue;
      const line = document.createElement('div');
      if(!item.recover){tray.append(line);monitor(item,line);continue}
      line.textContent = (item.reason||'복구된 질문')+' · '+ (item.q||'이전 버전에 질문 원문이 없어요.') + (item.files.length ? ' · 다시 첨부: ' + item.files.join(', ') : '');
      option(line, '입력창으로', async () => {
        if (box.value.trim()) {
          status.textContent = '입력창을 먼저 비워 주세요.';
          return;
        }
          const current = window.deskExtras.current();
          if (current.thread !== item.thread || current.project !== item.project || box.value.trim()) return;
          box.value = item.q||'';
          box.dispatchEvent(new Event('input'));
          box.focus();
          if (!item.files.length && window.deskBasics?.get('draft.' + JSON.stringify([item.project,item.thread])) === item.q) {
            forgetQuestion(item.key);
            controls();
          }
          status.textContent = item.files.length ? '다시 첨부할 파일: ' + item.files.join(', ') : '질문을 복구했어요.';
      });
      option(line, '목록에서 지우기', () => {
        forgetQuestion(item.key);
        controls();
      });
      tray.append(line);
    }
  }
  function controls(){
    const active = currentRun();
    $('#desk-new').disabled=reading;
    actionButton();
    tray.replaceChildren();
    showRecovered();
    queue.filter(here).forEach((q,i)=>{
      const line=document.createElement('div'),label=document.createElement('span');
      label.textContent='대기 · '+q.q;
      line.append(label);
      function button(text,fn){
        const b=document.createElement('button');
        b.type='button';
        b.textContent=text;
        b.onclick=fn;
        line.append(b);
        return b
      }
      if(active)button('지금 반영',()=>interrupt(active,q)).disabled=!active.accepted||active.stopping||i!==0;
      button('취소',()=>{
        forgetQuestion(q.key);
        queue.splice(queue.indexOf(q),1);
        controls()
      }).disabled=active?.merge===q;
      tray.append(line)
    })
  }
  async function interrupt(a,q){
    if(!a||a.stopping||!a.accepted)return;
    if(q&&(a.q.length+q.q.length+9>3000||a.body.files.length+q.body.files.length>12||[...a.files,...q.files].reduce((n,f)=>n+f.size,0)>40*1024*1024)){
      status.textContent='합치면 질문 또는 첨부 한도를 넘어요. 다음 질문으로 보낼게요.';
      return
    }
    a.stopping=true;
    a.merge=q;
    controls();
    try{
      await call(a.key,{},'/stop')
    }catch{
      a.stopping=false;
      // Stop acknowledgement is not the stop result; retain merge intent.
      if(here(a))status.textContent='중지 요청을 확인하지 못했어요.';
      controls()
    }
  }
  function actionButton(){
    const active = currentRun();
    const attached=form.querySelector('input[type=file]')?.files.length;
    const recovered=restored();
    const stopping=(!!recovered||!!active)&&!box.value.trim()&&!attached;
    send.type=stopping?'button':'submit';
    const label=stopping?'답변 중지':active?(window.deskDisplay?.merge()?'지금 반영':'대기열에 추가'):'질문 보내기';
    send.setAttribute('aria-label',label);
    send.title=label;
    arrow.style.display=stopping?'none':'';
    send.disabled=recovered&&stopping?(!recovered.running||!!recovered.stopping):stopping?(!active.accepted||!!active.stopping):reading
  }
  box.addEventListener('input',actionButton);
  form.addEventListener('change',e=>{
    if(e.target.type==='file')actionButton()
  });
  send.addEventListener('click',async e=>{
    if(send.type==='button'){
      e.preventDefault();
      const w=restored();
      if(!w){interrupt(currentRun(),null);return}
      if(!w.running||w.stopping)return;
      w.stopping=true;actionButton();
      try{await call(w.item.key,{},'/stop')}catch{w.stopping=false;if(here(w))status.textContent='중지 요청을 확인하지 못했어요.';actionButton()}
    }
  });
  function draft(x){
    const file=form.querySelector('input[type=file]');
    if(!box.value&&!file.files.length){
      box.value=x.q;
      const dt=new DataTransfer();
      x.files.forEach(f=>dt.items.add(f));
      file.files=dt.files;
      file.dispatchEvent(new Event('change'));
      box.focus();
      return true
    }
    return false
  }
  function option(node,text,fn){
    const b=document.createElement('button');
    b.type='button';
    b.textContent=text;
    b.onclick=fn;
    node.append(b)
  }
  async function run(x,reuse=false){
    if(here(x))window.deskDisplay?.next();
    const ownerKey = chatKey(x.body);
    activeRuns.set(ownerKey,x);
    x.accepted=!!x.serverAccepted;
    x.stopping=false;
    x.merge=null;
    controls();
    if(!reuse){
      x.user=document.createElement('div');
      x.user.className='desk-user';
      x.user.textContent=x.q;
      window.sentPics?.start(x);
      x.node=document.createElement('div');
      x.node.className='desk-assistant desk-progress';
      if(here(x)){
        thread.append(x.user,x.node);
        pane.classList.add('has-turn');
        thread.scrollTop=thread.scrollHeight
      }
    }
    const n=x.node;
    n.replaceChildren();
    let last,probe=false,failures=0,started=Date.now();
    try{
      for(;
      ;
      ){
        try{
          if(probe&&!x.accepted){try{last=await call(x.key)}catch(e){if(e.code!==404)throw e;probe=false;continue}}
          else last=x.accepted?await call(x.key):await call(x.key,x.body);
          failures=0;
          if(!x.accepted){
            x.accepted=true;
            markAccepted(x);
            controls();
            if(x.pendingMerge&&queuedFor(x.body)[0]===x.pendingMerge)await interrupt(x,x.pendingMerge)
          }
        }catch(e){
          if(e.code===409){
            if(Date.now()-started>60000){updateRecord(x.key,{recover:true,reason:'이 대화의 대기 시간 초과'});throw Error('이 대화의 대기를 종료했어요. 질문은 보관했어요.')}
            n.textContent='이 대화의 이전 답변을 기다리는 중…';
            await pause(Math.min(5000,900*(1+Math.floor((Date.now()-started)/10000))));
            continue
          }
          if(e.code&&e.code<500)throw e;
          if(++failures>=4){n.textContent='연결 확인을 일시 중단했어요. 자동 재전송하지 않아요.';if(!x.accepted)updateRecord(x.key,{reason:'접수 확인 필요'});return}
          probe=true;n.textContent=e.code>=500?'서버 오류 · 접수 상태를 다시 확인해요.':'연결 끊김 · 같은 요청 번호로 접수 상태를 확인하고 있어요.';
          await pause(Math.min(15000,1000*2**Math.min(failures,4)));
          continue
        }
        applyPanels(x.key,x.body,last);
        const lastStep=x.steps?.at(-1);
        window.deskBasics?.stage(x,last.stage);
        if(x.steps?.at(-1)!==lastStep)updateRecord(x.key,{steps:x.steps});
        if(!['queued','running','waiting'].includes(last.state)){if(last.state==='done')forgetQuestion(x.key);else updateRecord(x.key,{recover:true,reason:last.error||'요청이 중지되었거나 완료 여부가 불명확해요.'});break}
        window.deskDisplay.live(n,x,(x.stopping?'답변 중지 중':last.stage||'질문 준비 중')+' · '+Math.floor((Date.now()-started)/1000)+'초');
        await pause(550)
      }
      if(last.state==='done'){
        n.className='desk-assistant';
        n.textContent=last.answer;
        window.deskCitations?.(n,last.refs);
        window.deskBasics?.done(n,x,last);
        bindClassroomJobs(n,last);
        window.sentPics?.remember(x,last);
        window.deskExtras.done(x.q,last.answer,last.refs,last,x.body);
      }else if(last.state==='stopped'){
        if(x.merge){
          const y=x.merge;
          queue.splice(queue.indexOf(y),1);
          y.q=x.q+'\n\n추가 요청: '+y.q;
          y.files=[...x.files,...y.files];
          y.body={...x.body,use_materials:!!(x.body.use_materials||y.body.use_materials),question:y.q,files:[...x.body.files,...y.body.files]};
          rememberQuestion(y);forgetQuestion(x.key);
          queue.unshift(y);
          x.user.remove();
          n.remove()
        }else{
          n.textContent='중지됨 ';
          if(!here(x)||!draft(x))option(n,'질문 다시 편집',()=>{
            if(!draft(x))status.textContent='입력창을 먼저 비워 주세요.'
          })
        }
      }else throw Error(last.error||'응답 완료 여부를 확인할 수 없어요.')
    }catch(e){
      n.textContent=e.message+' ';
      option(n,'다시 시도',()=>{
        if(activeRuns.has(ownerKey)||queuedFor(x.body).length){
          status.textContent='이 대화의 이전 질문이 끝난 뒤 재시도하세요.';
          return
        }
        if(!here(x))return;
        if(!confirm('다시 요청하면 구독 사용량이 추가될 수 있어요. 재시도할까요?'))return;
        forgetQuestion(x.key);x.key=uid();rememberQuestion(x);
        run(x,true)
      })
    }finally{
      // An uncertain stop must never dispatch the follow-up alone.
      if(x.merge && last?.state!=='done' && last?.state!=='stopped'){
        const y=x.merge,i=queue.indexOf(y);if(i>=0){queue.splice(i,1);y.q=x.q+'\n\n추가 요청: '+y.q;y.files=[...x.files,...y.files];rememberQuestion(y);updateRecord(y.key,{recover:true,reason:'중지 결과 미확인 · 합친 질문을 확인한 뒤 보내세요.'})}
      }
      activeRuns.delete(ownerKey);
      controls();
      pump()
    }
  }
  function pump(){
    const queuedIds = new Set(queue.map(item => item.key));
    const unsettled = new Set(savedQuestions().filter(item => !item.recover && !queuedIds.has(item.key)).map(chatKey));
    for (const item of [...queue]) {
      const ownerKey = chatKey(item.body);
      if (activeRuns.has(ownerKey) || unsettled.has(ownerKey)) continue;
      queue.splice(queue.indexOf(item), 1);
      run(item);
    }
  }
  form.onsubmit=async e=>{
    e.preventDefault();

    const target=window.deskDisplay.merge(alternate)?currentRun():null;
    const typed=box.value.trim();
    const attachments=Array.from(form.querySelector('input[type=file]')?.files||[]);
    if((!typed&&!attachments.length)||reading)return;
    const label=typed||('첨부: '+attachments.map(f=>f.name).join(', ').slice(0,1500));
    const q=window.deskQuote?.compose(label)||label;
    if(q.length>3000){
      status.textContent='인용과 질문을 합쳐 3000자 이내로 입력하세요.';
      return
    }
    if(queuedFor(currentOwner()).length>=4){
      status.textContent='이 대화의 대기 질문은 최대 4개예요.';
      return
    }reading=true;
    controls();
    try{
      const file=form.querySelector('input[type=file]'),files=Array.from(file.files);
      const body={...await window.deskExtras.payload(),web_context:window.deskWebContext?.(),question:q};
      window.deskExtras.track(body);
      const item={key:uid(),q,body,files};
      body.enqueue=true;
      window.roostWorkflow.bindRevision(body);
      if(target?.accepted)body.interrupt_run=target.key;
      const receipt=await window.roostWorkflow.accept(item,()=>call(item.key,body));
      rememberQuestion(item);
      markAccepted(item);
      if(receipt.state==='running' && !currentRun() && !restored()){
        item.serverAccepted=true;
        run(item);
      }
      window.roostWorkflow.sent(body);
      window.deskQuote?.clear();
      if(box.value.trim()===typed&&here({body})){
        box.value='';
        window.deskBasics?.clear(body)
      }
      file.value='';
      file.dispatchEvent(new Event('change'));
      status.textContent='';
      controls();
    }catch(e){
      status.textContent=e.message
    }finally{
      reading=false;
      controls()
    }
  };
})();
