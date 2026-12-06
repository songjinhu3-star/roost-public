(()=>{const drawer=document.querySelector('#workspace-drawer'),btn=document.createElement('button');btn.type='button';btn.className='drawer-tool-row';btn.innerHTML='<svg aria-hidden="true" viewBox="0 0 24 24"><circle cx="10.5" cy="10.5" r="6.5"/><path d="m16 16 4 4"/></svg><span>자료 검색 · 개념 위키</span>';drawer.querySelector('nav').append(btn);const d=document.createElement('dialog');d.className='desk-knowledge';d.innerHTML=`<header><strong>자료 검색 · 개념 위키</strong><button aria-label="닫기">×</button></header><form><input required maxlength="100" placeholder="찾을 개념 또는 질문" aria-label="검색어"><button>검색</button></form><div data-topics></div><button data-save>이 개념을 위키에 저장</button><p role="status"></p><section></section>`;document.body.append(d);const $=s=>d.querySelector(s),input=$('input'),res=$('section'),msg=$('p');let scope='';const call=async(p,b)=>{const r=await fetch('/api/study-workspace/'+p,b?{method:'POST',headers:{'Content-Type':'application/json','X-Notes-Client':'local'},body:JSON.stringify(b)}:{});const data=await r.json();if(!r.ok)throw Error(typeof data.detail==='string'?data.detail:'자료를 불러오지 못했어요.');return data};function card(r){const article=document.createElement('article'),h=document.createElement('strong'),p=document.createElement('p'),a=document.createElement('a');h.textContent=`[${r.number}] ${r.course} · ${r.name} · ${r.location}`;p.textContent=r.text;a.textContent='원본 열기 ↗';a.target='_blank';a.rel='noopener';a.href='/api/files/'+encodeURIComponent(r.file_id)+'/open'+(/^PDF (\d+)쪽/.test(r.location)?'#page='+RegExp.$1:'');article.append(h,p,a);return article}function display(){if(!d.open)d.showModal()}function showRef(r){++revision;owner=window.deskExtras.current();source.value='classroom';scope=r.course_id||'';settings.hidden=true;$('[data-save]').hidden=$('[data-topics]').hidden=true;input.value='';res.replaceChildren(card(r));msg.textContent='답변을 작성할 때 참고한 원문';display()}window.deskCitations=(node,refs)=>{node._quoteRefs=refs;if(!refs?.length)return;const text=node.textContent;node.replaceChildren();for(const s of text.split(/(\[\d+\])/)){const match=/^\[(\d+)\]$/.exec(s);const ref=match&&refs.find(item=>Number(item.number)===Number(match[1]));if(ref){const b=document.createElement('button');b.textContent=s;b.title='인용 원문 보기';b.onclick=()=>showRef(ref);node.append(b)}else node.append(s)}const det=document.createElement('details'),sum=document.createElement('summary');sum.textContent='검색에 사용한 자료 '+refs.length+'개';det.append(sum);refs.forEach(r=>det.append(card(r)));node.append(det)};const source=document.createElement('select');
source.setAttribute('aria-label','검색할 자료');
source.append(new Option('프로젝트 공용 문서','project'),new Option('현재 대화 첨부','thread'),new Option('강의자료 · 개념 위키','classroom'));
d.querySelector('form').before(source);
let owner,revision=0;
const settings=document.createElement('details');
settings.innerHTML='<summary>프로젝트 지침 · 문서 추가</summary><label>프로젝트 지침<textarea maxlength="3000"></textarea></label><button type="button">지침 저장</button><label>공용 문서 추가<input type="file" accept=".txt,.md,.csv,.pdf,.docx,.pptx"></label>';
source.after(settings);
const contextPath=()=> 'projects/'+encodeURIComponent(owner.project)+'/context';
settings.ontoggle=async()=>{
  if(!settings.open)return;
  const context=contextPath(),field=settings.querySelector('textarea'),save=settings.querySelector('button');
  field.disabled=save.disabled=true;
  try{const data=await call(context);if(context===contextPath()){field.value=data.guide;field.disabled=save.disabled=false}}
  catch(e){msg.textContent=e.message}
};
settings.querySelector('button').onclick=async()=>{
  try{await call(contextPath(),{guide:settings.querySelector('textarea').value});msg.textContent='프로젝트 지침을 저장했어요.'}
  catch(e){msg.textContent=e.message}
};
settings.querySelector('input').onchange=async event=>{
  const field=event.target,file=field.files[0],context=contextPath();
  if(!file)return;
  try{
    if(file.size>20*1024*1024)throw Error('20MB 이하의 문서를 선택하세요.');
    const data=await new Promise((resolve,reject)=>{const reader=new FileReader();
      reader.onload=()=>resolve(reader.result.split(',')[1]);reader.onerror=()=>reject(Error('파일을 읽지 못했어요.'));reader.readAsDataURL(file)});
    await call(context,{files:[{name:file.name,data}]});
    if(context===contextPath())await run('search');
  }catch(e){msg.textContent=e.message}finally{field.value=''}
};
async function topics(version){
  const ts=await call('wiki');if(version!==revision)return;
  $('[data-topics]').replaceChildren(...ts.filter(t=>t.scope===scope).map(t=>{const b=document.createElement('button');b.textContent=t.term;b.onclick=()=>{input.value=t.term;run('wiki')};return b}))
}
async function run(path,save=false){
  const version=++revision,type=source.value,q=input.value.trim(),lecture=type==='classroom';
  settings.hidden=type!=='project';$('[data-save]').hidden=$('[data-topics]').hidden=!lecture;
  input.required=lecture;input.placeholder=lecture?'찾을 개념 또는 질문':type==='thread'?'첨부 파일명 검색':'문서 이름 또는 내용 검색';
  res.replaceChildren();msg.textContent='';
  try{
    if(lecture){
      if(!q){await topics(version);return}
      const data=await call(path,{query:q,course:scope,save});
      if(version!==revision)return;
      res.replaceChildren(...data.sources.map(card));msg.textContent=(save&&data.sources.length?'개념을 저장했어요. ':'')+'관련 원문 '+data.sources.length+'개'+(data.missing?' · 사용할 수 없는 이전 출처 '+data.missing+'개':'')+(data.related?.length?' · 연관 개념: '+data.related.join(', '):'');
      await topics(version);
    }else{
      const params=new URLSearchParams({source:type,thread:owner.thread,q});
      const rows=await call('projects/'+encodeURIComponent(owner.project)+'/library?'+params);
      if(version!==revision)return;
      for(const row of rows){
        const article=document.createElement('article'),title=document.createElement(row.turn?'a':'strong');
        title.textContent=row.name;
        if(row.turn){title.href='/api/study-workspace/originals/'+row.turn+'/'+row.slot+'?'+new URLSearchParams(owner);title.target='_blank';title.rel='noopener'}
        article.append(title);
        if(row.text){const body=document.createElement('p');body.textContent=row.text;article.append(body)}
        res.append(article);
      }
      msg.textContent=rows.length?'자료 '+rows.length+'개':'표시할 자료가 없어요.';
    }
  }catch(e){if(version===revision)msg.textContent=e.message}
}
btn.onclick=()=>{owner=window.deskExtras.current();source.value='project';settings.open=false;scope=window.deskExtras.courseOf(owner.thread);if(scope==='@workspace')scope='';
  drawer.close();input.value='';display();run('search')};
source.onchange=()=>run('search');$('header button').onclick=()=>d.close();$('form').onsubmit=e=>{e.preventDefault();run('search')};$('[data-save]').onclick=()=>run('wiki',true)})();
(()=>{const form=document.querySelector('.desk-compose'),box=form.querySelector('textarea'),chip=document.createElement('div'),label=document.createElement('span'),remove=document.createElement('button'),pick=document.createElement('button');let candidate=null,quote=null;chip.hidden=true;chip.style.cssText='border-left:3px solid #70967b;padding:4px 8px;margin-bottom:5px';remove.type=pick.type='button';remove.textContent='×';remove.setAttribute('aria-label','인용 제거');remove.style.cssText='width:28px;height:28px;padding:0;margin-left:6px';chip.append(label,remove);form.prepend(chip);remove.onclick=()=>{quote=null;chip.hidden=true};pick.textContent='이 부분 질문';pick.hidden=true;pick.style.cssText='position:fixed;z-index:99;background:#294e3d;color:white;border-radius:16px;font-size:13px;padding:6px 12px';document.body.append(pick);function update(){const sel=getSelection();if(!sel.rangeCount||sel.isCollapsed){if(document.activeElement!==pick)pick.hidden=true;return}const range=sel.getRangeAt(0),el=n=>n.nodeType===1?n:n.parentElement;const root=el(range.startContainer)?.closest('.desk-thread .desk-assistant:not(.desk-progress),.desk-knowledge article p');if(!root||!root.contains(range.endContainer)){pick.hidden=true;return}const text=sel.toString().trim();if(!text){pick.hidden=true;return}let source='에이전트 답변';const dlg=root.closest('dialog');if(dlg)source=root.closest('article').querySelector('strong')?.textContent||'강의 원문';else{const refs=root._quoteRefs||[];const after=range.cloneRange();after.selectNodeContents(root);after.setStart(range.endContainer,range.endOffset);const ids=[...(text+(after.toString().match(/^\s*(?:\[\d+\]\s*)+/)?.[0]||'')).matchAll(/\[(\d+)\]/g)].map(x=>Number(x[1]));const labels=[...new Set(ids)].map(i=>refs[i-1]).filter(Boolean).map(r=>[r.course,r.name,r.location].filter(Boolean).join(' · '));if(labels.length)source+=' · '+labels.join('; ')}candidate={text,source};const rect=range.getBoundingClientRect();(dlg||document.body).append(pick);pick.hidden=false;pick.replaceChildren(document.createTextNode('이 부분 질문'));pick.style.left=Math.max(4,Math.min(innerWidth-pick.offsetWidth-4,rect.left))+'px';pick.style.top=(rect.bottom+pick.offsetHeight+8<innerHeight?rect.bottom+4:Math.max(4,rect.top-pick.offsetHeight-4))+'px'}document.addEventListener('selectionchange',update);pick.onpointerdown=e=>e.preventDefault();pick.onclick=()=>{if(!candidate)return;if(candidate.text.length>2000){alert('한 번에 2000자 이내로 선택해 주세요.');return}quote=candidate;label.textContent='❝ '+quote.text.slice(0,90)+(quote.text.length>90?'…':'');label.title=quote.source;chip.hidden=false;pick.closest('dialog')?.close();pick.hidden=true;getSelection().removeAllRanges();box.focus()};window.deskQuote={clear:()=>remove.click(),compose:q=>quote?'인용 ('+quote.source+'):\n'+quote.text+'\n\n질문: '+q:q};})();
