(() => {
  const labels={queued:'접수 · 실행 대기',running:'진행 중',waiting:'응답 필요',done:'완료',failed:'실패',unknown:'중단됨',stopped:'중지됨'};
  const base='/api/study-workspace/';
  const encode=encodeURIComponent;
  const make=(tag,text)=>Object.assign(document.createElement(tag),{textContent:text||''});
  function button(name,fn){
    const b=make('button',name);b.type='button';b.onclick=async()=>{try{await fn()}catch(e){b.title=e.message;window.alert(e.message)}};return b;
  }
  function link(text,url){const a=make('a',text);a.href=url;return a}
  async function request(url,body){
    const r=await fetch(base+url,body?{method:'POST',headers:{'Content-Type':'application/json','X-Notes-Client':'local'},body:JSON.stringify(body)}:{cache:'no-store'});
    if(!r.ok)throw Error((await r.json()).detail||'작업을 확인하지 못했어요.');
    return r.json();
  }
  const owner=()=>window.botSidebar?.workflowOwner()||{...window.deskExtras?.current(),compose:document.querySelector('.desk-compose'),box:document.querySelector('.desk-compose textarea')};
  const key=o=>JSON.stringify([o.project,o.thread]);
  const revisions=new Map();
  const panel=make('details');panel.className='workflow-status';
  let painted='',busy=false,previous=new Map(),lastProject='',openKey='';
  async function navigate(project,thread){
    if(window.deskExtras.current().project!==project)await window.deskExtras.selectProject(project);
    if(thread.startsWith('bot-'))return window.botSidebar.openById(thread.slice(4));
    await window.botSidebar?.leave?.();window.deskExtras.newIn('@workspace','',thread);
  }
  function result(row,ctx){
    const card=make('div');card.className='workflow-item';
    card.append(make('strong',labels[row.state]||row.state),make('span',row.question));
    if(row.last_stage)card.append(make('small','마지막 단계 · '+row.last_stage));
    if(row.checkpoint){
      const note=make('details');
      note.append(make('summary','저장한 작업 메모'),make('p',row.checkpoint));
      card.append(note);
    }
    if(row.error)card.append(make('small',row.error));
    if(row.source)card.append(link('이전판 · '+row.source_name,base+'artifacts/'+encode(row.source)));
    if(row.filename){
      const url=row.artifact?'artifacts/'+encode(row.artifact):'runs/'+encode(row.id)+'/draft';
      card.append(link(row.filename,base+url));
      if(row.artifact)card.append(button('이 파일 수정',()=>{
        revisions.set(key(ctx),row.artifact);
        ctx.box.value='「'+row.filename+'」 수정 요청: '+ctx.box.value;
        ctx.box.dispatchEvent(new Event('input'));ctx.box.focus();
      }));
    }
    if(row.state==='waiting'&&row.pending_question){
      const input=make('input');input.placeholder='이 질문에 답하기';input.maxLength=3000;input.setAttribute('aria-label',row.pending_question);
      card.append(make('p',row.pending_question),input,button('답변 보내기',async()=>{
        if(!input.value.trim())return;
        await request('runs/'+row.id+'/reply',{answer:input.value,seq:row.seq});painted='';await refresh();
      }));
    }
    if(row.state==='queued')card.append(button('대기 취소',async()=>{await request('runs/'+row.id+'/stop',{});await refresh()}));
    for(const a of row.assignments||[]){
      const detail=make('details');detail.append(make('summary',a.name+' · '+(labels[a.state]||a.state)),make('p',a.task),make('p',a.reply));card.append(detail);
    }
    return card;
  }
  async function refresh(){
    if(busy||document.hidden||!['#agent','#split',''].includes(location.hash))return;
    const ctx=owner();if(!ctx.project||!ctx.compose)return;busy=true;
    try{
      const prefix='projects/'+encode(ctx.project)+'/workflow';
      const [rows,current]=await Promise.all([request(prefix),request(prefix+'?thread='+encode(ctx.thread))]);
      if(key(owner())!==key(ctx))return;
      const active=new Map();
      for(const row of rows)if(!active.has(row.thread))active.set(row.thread,row);
      for(const el of document.querySelectorAll('#workspace-drawer [data-thread],.bs-row[data-manual-order-id]')){
        const row=active.get(el.dataset.thread||'bot-'+el.dataset.manualOrderId);
        if(row&&['waiting','running','queued','failed'].includes(row.state))el.dataset.workflow=labels[row.state];else delete el.dataset.workflow;
      }
      const known=new Set(window.deskExtras.threads().map(([id])=>id));
      const changed=rows.some(row=>previous.get(row.id)!==row.state&&(previous.has(row.id)||!known.has(row.thread))&&!row.thread.startsWith('bot-'));
      const botChanged=ctx.thread.startsWith('bot-')&&rows.some(row=>row.thread===ctx.thread&&previous.get(row.id)!==row.state);
      previous=new Map(rows.map(row=>[row.id,row.state]));
      if(botChanged)await window.botSidebar.syncWorkflow();
      if(changed&&!ctx.thread.startsWith('bot-')&&!window.deskUI.busy())await window.deskExtras.sync(ctx);
      lastProject=ctx.project;
      if(key(owner())!==key(ctx))return;
      const sign=key(ctx)+JSON.stringify(current);
      if(panel.nextElementSibling!==ctx.compose)ctx.compose.before(panel);
      if(sign===painted||panel.contains(document.activeElement)&&document.activeElement.tagName==='INPUT'&&openKey===key(ctx)&&current.some(row=>row.pending_question))return;
      painted=sign;panel.hidden=!current.length;
      const first=current[0];const question=first?.pending_question;
      if(openKey!==key(ctx)||question&&panel.dataset.question!==question)panel.open=!!question;
      openKey=key(ctx);panel.dataset.question=question||'';
      panel.replaceChildren(make('summary',first?(first.stage||labels[first.state])+' · 작업 기록':'작업 기록'));
      for(const row of current)panel.append(result(row,ctx));
    }catch(e){panel.title=e.message}finally{busy=false}
  }
  async function search(input,project,q){
    let box=input.parentElement.querySelector('.workflow-search');
    if(!box){box=make('div');box.className='workflow-search';input.after(box)}
    box.replaceChildren();if(!q)return;
    const rows=await request('projects/'+encode(project)+'/workflow?q='+encode(q));
    if(input.value.trim().toLocaleLowerCase()!==q||!input.isConnected)return;
    for(const row of rows.slice(0,12)){
      const item=make('div');
      item.append(button(row.question,()=>navigate(project,row.thread)));
      if(row.artifact)item.append(link(row.filename,base+'artifacts/'+encode(row.artifact)));
      box.append(item);
    }
  }
  window.roostWorkflow={label:s=>labels[s]||s,search,bindRevision(body){body.source_artifact=revisions.get(key(body))},sent(body){revisions.delete(key(body));refresh()},async accept(item,send){
    const data=JSON.stringify(item.body);
    const hash=window.crypto.subtle?await crypto.subtle.digest('SHA-256',new TextEncoder().encode(data)):null;
    const slot='roost-submit:'+(hash?Array.from(new Uint8Array(hash)).join('.'):item.key);
    item.key=sessionStorage.getItem(slot)||item.key;sessionStorage.setItem(slot,item.key);
    const receipt=await send();sessionStorage.removeItem(slot);return receipt;
  }};
  setInterval(refresh,2500);window.addEventListener('focus',refresh);
})();
