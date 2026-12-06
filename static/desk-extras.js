(()=>{'use strict';const $=s=>document.querySelector(s),drawer=$('#workspace-drawer'),foot=$('.desk-compose footer'),scope=foot.querySelector('select'),status=$('.desk-status');const panel=document.createElement('section');panel.className='desk-library';panel.innerHTML=`<label>자료 검색 범위 <span data-slot></span></label><label>스페이스<select data-sp></select></label><button data-create="space">＋ 스페이스</button><label>프로젝트<select data-pr></select></label><button data-create="project">＋ 프로젝트</button><details><summary>프로젝트 지침 · 공용 자료</summary><textarea data-guide placeholder="이 프로젝트의 모든 대화에 적용할 지침"></textarea><button data-save>지침 저장</button><label>공용 문서 추가<input type="file" data-doc accept=".txt,.md,.csv,.pdf,.docx,.pptx"></label><small data-docs></small></details><label>프로젝트 대화<select data-chat></select></label><small data-msg role="status"></small>`;drawer.querySelector('nav').after(panel);const el=s=>panel.querySelector(s);el('[data-slot]').append(scope);const tools=document.createElement('div');tools.className='desk-tools';tools.innerHTML=`<label class="desk-clip" title="파일·사진 첨부">＋<input aria-label="파일·사진 첨부" type="file" multiple accept="image/*,.pdf,.txt,.md,.csv,.docx,.pptx"></label><select aria-label="답변 모델"><option value="">설정 따르기</option></select><small></small><button type="button" hidden aria-label="첨부 비우기">×</button>`;foot.prepend(tools);const file=tools.querySelector('input'),model=tools.querySelector('select'),clear=tools.querySelector('button');const pending=new Map();function projectPending(project=pid){if(!pending.has(project))pending.set(project,new Map());return pending.get(project)}let draftCourse='@workspace';const saved=()=>window.deskUI.pending?.().filter(x=>x.project===pid)||[];const courseOf=k=>{const t=turns.find(t=>t.thread===k);return t?(t.course??'@workspace'):(projectPending().get(k)?.course??saved().find(x=>x.thread===k)?.course??draftCourse)};let pid='default',tid=crypto.randomUUID?.()||String(Date.now()),turns=[],catalog,ready=false;const id=()=>globalThis.crypto.randomUUID?.()||String(Date.now());const req=async(p,body)=>{const r=await fetch('/api/study-workspace/'+p,body?{method:'POST',headers:{'Content-Type':'application/json','X-Notes-Client':'local'},body:JSON.stringify(body)}:{});const d=await r.json();if(!r.ok)throw Error(d.detail||'요청 실패');return d};const guard=f=>async()=>{try{if(window.deskUI.busy())throw Error('답변을 받은 뒤 변경하세요.');await f();}catch(e){el('[data-msg]').textContent=e.message}};const opts=(sel,rows)=>sel.replaceChildren(...rows.map(r=>new Option(r.name,r.id)));function fileState(){tools.querySelector('small').textContent=Array.from(file.files,f=>f.name).join(', ');clear.hidden=!file.files.length}let defaultModel='', defaultEffort='';const picks=Object.create(null),prefix='lecture-desk:pick:v1:';function tabKey(k){return k.startsWith('active:')||k==='tab-project'}function get(k){try{return JSON.parse(tabKey(k)?(sessionStorage.getItem(prefix+k)??localStorage.getItem(prefix+k)):localStorage.getItem(prefix+k))}catch{return null}}function put(k,v){try{(tabKey(k)?sessionStorage:localStorage).setItem(prefix+k,JSON.stringify(v))}catch{}}function chosen(){return picks[pid+':'+tid]||get(pid+':'+tid)||['','']}function savePick(){const k=pid+':'+tid;picks[k]=[model.value,effort.value];put(k,picks[k]);put('active:'+pid,[tid,courseOf(tid),!turns.some(t=>t.thread===tid)])}function applyPick(){const [m,e]=chosen();model.value=m;refreshEffort();if ([...effort.options].some(option => option.value === e)) effort.value=e;refreshLabels()}let modelCatalog=[];const effort=document.createElement('select');effort.setAttribute('aria-label','사고 수준');tools.append(effort);effort.onchange=savePick;function configureEffort(effort,model) {
  const selected = model || defaultModel;
  const m = modelCatalog.find(row => selected ? row.id === selected : row.isDefault);
  const labels = {minimal:'Minimal', low:'Low', medium:'Medium', high:'High', xhigh:'Extra High'};
  const levels = [...new Set((m?.supportedReasoningEfforts || []).map(row => row.reasoningEffort).filter(Boolean))];
  effort.replaceChildren(...levels.map(level => new Option(labels[level] || level, level)));
  effort.hidden = !levels.length;
  effort.disabled = !levels.length;
  const preferred = (!model || model === defaultModel) ? defaultEffort : '';
  effort.value = [preferred, m?.defaultReasoningEffort, levels[0]].find(level => levels.includes(level)) || '';
}
function refreshEffort(){configureEffort(effort,model.value)}
function composerLabels(modelSelect,effortSelect) {
  function wrap(select,kind) {
    const label=document.createElement('label'), text=document.createElement('span');
    label.className='composer-choice choice-'+kind;
    select.before(label);
    label.append(text,select);
    return value=>{
      text.textContent=value;
      label.title=value;
      label.hidden=select.hidden;
    };
  }
  const showModel=wrap(modelSelect,'model'), showEffort=wrap(effortSelect,'effort');
  function refresh() {
    const id=modelSelect.value || defaultModel;
    const item=modelCatalog.find(m=>id ? m.id===id : m.isDefault);
    showModel(item?.displayName || item?.id || id || '모델 선택');
    showEffort(effortSelect.selectedOptions[0]?.text || '');
  }
  modelSelect.addEventListener('change',refresh);
  effortSelect.addEventListener('change',refresh);
  refresh();
  return refresh;
}
const refreshLabels=composerLabels(model,effort);
refreshEffort();
refreshLabels();
model.onchange=()=>{refreshEffort();savePick();refreshLabels()};
model.addEventListener('focus',()=>models());
new MutationObserver(applyPick).observe(model,{childList:true});
clear.onclick=()=>{file.value='';file.dispatchEvent(new Event('change',{bubbles:true}));fileState()};file.onchange=fileState;async function encode(fs){if(fs.length>12||Array.from(fs).some(f=>f.size>20*1024*1024)||Array.from(fs).reduce((a,f)=>a+f.size,0)>40*1024*1024)throw Error('첨부는 12개, 파일당 20MB·합계 40MB까지입니다.');return Promise.all(Array.from(fs,f=>new Promise((resolve,reject)=>{const rd=new FileReader();rd.onerror=()=>reject(Error('파일 읽기 실패'));rd.onload=()=>resolve({name:f.name,data:rd.result.split(',')[1]});rd.readAsDataURL(f)})))}function chats(){const m=new Map();turns.forEach(t=>{if(!m.has(t.thread))m.set(t.thread,t.question.slice(0,40))});for(const [k,v] of projectPending())if(!m.has(k))m.set(k,v.title);if(!m.has(tid))m.set(tid,'새 대화');opts(el('[data-chat]'),Array.from(m,([id,name])=>({id,name})));el('[data-chat]').value=tid;drawer.dispatchEvent(new Event('threadlist'))}const scopeLabel=document.createElement('small');
$('.desk-compose textarea').before(scopeLabel);
function showScope(){
  const id=courseOf(tid);
  const name=Array.from(scope.options).find(option=>option.value===id)?.text;
  scopeLabel.hidden=!id||id==='@workspace';
  scopeLabel.textContent=id?(name || '선택한 과목')+' · 강의 요청 시 연결':'전체 과목 자료에서 검색';
}
let courseOptionsRequest;
function loadCourseOptions(){
  if(!courseOptionsRequest)courseOptionsRequest=fetch('/api/courses').then(async response=>{
    if(!response.ok)throw Error('과목을 불러올 수 없어요.');
    const courses=await response.json();
    scope.replaceChildren(new Option('전체 과목',''),...courses.map(c=>new Option(c.name,c.id)));
    scope.value=courseOf(tid);
  }).catch(error=>{courseOptionsRequest=null;status.textContent=error.message});
  return courseOptionsRequest;
}
scope.addEventListener('focus',loadCourseOptions);
new MutationObserver(showScope).observe(scope,{childList:true});
let historyVersion=0;
async function loadHistory(keepComposer){
  const version=++historyVersion, project=pid, thread=tid, log=document.querySelector('.desk-thread');
  if(!keepComposer)window.deskUI.restore([],false);
  const hasHistory=turns.some(t=>t.thread===thread);
  log.setAttribute('aria-busy',String(hasHistory));
  if(!hasHistory)return;
  document.getElementById('study-desk').classList.add('has-turn');
  let loaded=[];
  const path='projects/'+encodeURIComponent(project)+'/turns?thread='+encodeURIComponent(thread)+'&limit=40';
  async function page(older=false){
    const batch=await req(path+(older?'&before='+loaded[0].turn_id:''));
    if(version!==historyVersion||pid!==project||tid!==thread)return;
    const height=log.scrollHeight,top=log.scrollTop;
    loaded=batch.concat(loaded);
    window.deskUI.restore(loaded,true);
    if(batch.length===40){
      const more=document.createElement('button');more.type='button';more.textContent='이전 대화 보기';
      more.onclick=async()=>{more.disabled=true;try{await page(true)}catch(e){more.disabled=false;status.textContent=e.message}};
      log.prepend(more);
    }
    if(older)log.scrollTop=top+log.scrollHeight-height;
  }
  try{await page()}catch(e){if(version===historyVersion)status.textContent=e.message}
  finally{if(version===historyVersion)log.setAttribute('aria-busy','false')}
}
function render(keepComposer=false){showScope();const box=document.querySelector('.desk-compose textarea');box.placeholder='작업할 내용이나 질문을 적어 주세요';put('active:'+pid,[tid,courseOf(tid),!turns.some(t=>t.thread===tid)]);scope.value=courseOf(tid);applyPick();chats();loadHistory(keepComposer);if(!keepComposer)clear.click();window.workspaceTerminals?.openThread(pid,tid).catch(e=>{status.textContent=e.message})}async function project(p){const [ts,ctx]=await Promise.all([req(`projects/${p}/threads`),req(`projects/${p}/context`)]);pid=p;put('tab-project',[el('[data-sp]').value,p]);turns=ts;const prev=get('active:'+p);if(prev&&(ts.some(t=>t.thread===prev[0])||prev[2]===true)){tid=prev[0];draftCourse=prev[1]||''}else {draftCourse='@workspace';tid=ts.findLast(t=>!t.thread.startsWith('bot-'))?.thread||id();}el('[data-guide]').value=ctx.guide;el('[data-docs]').textContent=ctx.docs.map(x=>x.name).join(', ');render();$('.desk-heading small').textContent=el('[data-sp]').selectedOptions[0].text+' / '+el('[data-pr]').selectedOptions[0].text}async function groups(sp,p){catalog=await req('groups');opts(el('[data-sp]'),catalog.spaces);const prev=!sp&&!p?get('tab-project'):null;el('[data-sp]').value=sp||(catalog.spaces.some(x=>x.id===prev?.[0])?prev[0]:'default');const ps=catalog.projects.filter(x=>x.space===el('[data-sp]').value);opts(el('[data-pr]'),ps);el('[data-pr]').value=p||(ps.some(x=>x.id===prev?.[1])?prev[1]:ps[0].id);await project(el('[data-pr]').value);ready=true}el('[data-sp]').onchange=guard(()=>groups(el('[data-sp]').value));el('[data-pr]').onchange=guard(()=>project(el('[data-pr]').value));el('[data-chat]').onchange=()=>{if(window.deskUI.reading())return;tid=el('[data-chat]').value;render();location.hash='agent';drawer.close()};panel.querySelectorAll('[data-create]').forEach(b=>b.onclick=guard(async()=>{const kind=b.dataset.create,name=prompt(kind==='space'?'새 스페이스 이름':'새 프로젝트 이름');if(!name?.trim())return;const sp=el('[data-sp]').value;const v=await req('groups',{kind,name,space:sp});await groups(kind==='space'?v.id:sp,kind==='project'?v.id:null)}));el('[data-save]').onclick=guard(async()=>{await req(`projects/${pid}/context`,{guide:el('[data-guide]').value});el('[data-msg]').textContent='지침을 저장했어요.'});el('[data-doc]').onchange=guard(async()=>{await req(`projects/${pid}/context`,{files:await encode(el('[data-doc]').files)});el('[data-doc]').value='';const ctx=await req(`projects/${pid}/context`);el('[data-docs]').textContent=ctx.docs.map(x=>x.name).join(', ')});$('#desk-new').addEventListener('click',()=>{if(!window.deskUI.reading()){draftCourse='@workspace';tid=(/^ws-[a-f0-9]{16}-/.exec(tid)?.[0]||'')+id();render()}});window.deskExtras={encodeFiles:encode,configureEffort,composerLabels,copyModelOptions(target){target.replaceChildren(...Array.from(model.children,node=>node.cloneNode(true)))},courseOf,projectList:()=>req("groups"),async selectProject(id){if(window.deskUI.reading())throw Error("첨부 준비가 끝난 뒤 프로젝트를 바꾸세요.");const list=await req("groups"),target=list.projects.find(item=>item.id===id);if(!target)throw Error("프로젝트를 찾을 수 없어요.");await groups(target.space,target.id)},async fork(turn_id){const project=pid,thread=tid;const f=await req(`projects/${encodeURIComponent(project)}/fork`,{thread,turn_id});const ts=await req(`projects/${encodeURIComponent(project)}/threads`);if(pid!==project)return;turns=ts;if(tid===thread)tid=f.thread;render();drawer.dispatchEvent(new Event('fork-created'));if(tid===f.thread){status.textContent='여기서부터 새 대화예요.';window.deskUI.focusChatOnOpen()}},newIn(c,folder='',threadId=null){if(window.deskUI.reading())return;draftCourse=c;tid=threadId||((c==='@workspace'&&/^[a-f0-9]{16}$/.test(folder)?'ws-'+folder+'-':'')+id());render();drawer.close();location.hash='agent';window.deskUI.focusChatOnOpen()},async moveTo(k,c){await req(`projects/${pid}/thread-course`,{thread:k,course:c});for(const t of turns)if(t.thread===k)t.course=c;scope.value=courseOf(tid);showScope();chats()},track(x){projectPending(x.project).set(x.thread,{title:x.question.slice(0,40),course:x.course});chats()},threads(){const m=new Map();for(const t of turns){const title=m.get(t.thread)||t.question.slice(0,60);m.delete(t.thread);m.set(t.thread,title)}for(const [k,v] of projectPending())if(!m.has(k))m.set(k,v.title);for(const x of saved())if(!m.has(x.thread))m.set(x.thread,(x.q||'진행 중인 대화').slice(0,40));return [...m].reverse()},containsText:(k,q)=>turns.some(t=>t.thread===k&&[t.question,t.answer?.split('[[study-figure:')[0]].some(v=>v?.toLocaleLowerCase().includes(q))),lastReplyAt:k=>turns.findLast(t=>t.thread===k)?.ended ?? turns.findLast(t=>t.thread===k)?.trace?.timing?.end,botPreview:k=>{const t=turns.findLast(t=>t.thread===k);return (t?.preview||t?.answer||t?.question||"").split("[[study-figure:")[0].trim().slice(0,100)},latestTurn:k=>turns.findLast(t=>t.thread===k)?.turn_id||0,current:()=>({project:pid,thread:tid}),async sync(owner){const previous=tid,project=pid;const next=await req(`projects/${project}/threads`);if(project!==pid||(owner&&owner.thread!==tid))return;turns=next;if(!turns.some(x=>x.thread===tid)&&!get('active:'+pid)?.[2])tid=turns.findLast(t=>!t.thread.startsWith('bot-'))?.thread||id();render(previous===tid)},prefModel(m, level){defaultModel=m;defaultEffort=level;applyPick();window.dispatchEvent(new Event('desk-model-options'))},async payload(){if(!ready)throw Error('프로젝트 목록을 확인해 주세요.');const [wanted]=chosen();if(wanted&&model.value!==wanted)throw Error('저장된 모델을 아직 사용할 수 없어요. 모델 목록을 확인하거나 다른 모델을 선택해 주세요.');return {project:pid,thread:tid,use_materials:/^\s*\/강의자료(?:\s|$)/u.test($('.desk-compose textarea').value),course:courseOf(tid),model:model.value,effort:effort.value,files:await encode(file.files)}},done(q,a,refs,last,owner){projectPending(owner.project).delete(owner.thread);if(owner.project!==pid||turns.some(t=>t.turn_id===last.turn_id))return;turns.push({originals:last.originals,trace:last.trace,turn_id:last.turn_id,graph:last.graph,thread:owner.thread,course:owner.course,question:q,answer:a,refs});turns.sort((a,b)=>a.turn_id-b.turn_id);chats()}};req('preferences').then(p=>{defaultModel=p.model;defaultEffort=p.effort;applyPick();window.dispatchEvent(new Event('desk-model-options'))}).catch(()=>{});// Later deferred scripts install the final answer renderer before DOMContentLoaded.
document.addEventListener('DOMContentLoaded',()=>groups().catch(e=>status.textContent=e.message),{once:true});
let loading = false;
let catalogTime = 0;
let catalogEpoch = 0;
async function models(force = false) {
  if (force) { catalogTime = 0; catalogEpoch++; }
  if (loading || Date.now() - catalogTime < 30000) return;
  const epoch = catalogEpoch;
  loading = true;
  try {
    const response = await req('models');
    if (epoch !== catalogEpoch) return;
    modelCatalog = response.models;
    const groups = new Map();
    for (const item of modelCatalog) {
      if (!groups.has(item.provider)) {
        const group = document.createElement('optgroup');
        group.label = item.providerName;
        groups.set(item.provider, group);
      }
      groups.get(item.provider).append(new Option(item.displayName || item.id, item.id));
    }
    model.replaceChildren(new Option('설정 따르기', ''), ...groups.values());
    catalogTime = Date.now();
    window.dispatchEvent(new Event('desk-model-options'));
  } catch {
    status.textContent = '모델 목록을 불러오지 못했어요. 연결을 확인해 주세요.';
  } finally {
    loading = false;
    if (epoch !== catalogEpoch) models();
  }
}
window.addEventListener('desk-providers-changed', () => models(true));
window.addEventListener('hashchange', () => {
  if (['#agent', '#split', '#space'].includes(location.hash)) models();
});
if (['#agent', '#split', '#space'].includes(location.hash)) models();
})();
