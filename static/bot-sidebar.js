(() => {
  'use strict';
  const desk=document.querySelector('#study-desk'), drawer=document.querySelector('#workspace-drawer');
  const layout=drawer.querySelector('.drawer-layout'), footer=layout.querySelector('footer'), brand=layout.querySelector('#drawer-name');
  const chatTitle=brand.textContent, chief={id:'chief',name:'Chief',kind:'bot',options:{},members:[]};
  let inBotApp=false;
  const art=window.botArt;

  function el(tag,cls,text){const n=document.createElement(tag);if(cls)n.className=cls;if(text)n.textContent=text;return n}
  function btn(label,fn,cls=''){const n=el('button',cls,label);n.type='button';n.onclick=async()=>{try{await fn()}catch(e){report(e)}};return n}
  function icon(glyph,title,fn){const b=btn(glyph,fn,'bs-icon');b.title=title;b.setAttribute('aria-label',title);return b}
  const glyphs={
    close:'M6 6l12 12M18 6 6 18',
    plus:'M12 4v16M4 12h16',
    section:'M3 7h7l2 2h9v10H3Z',
    group:'M16 20v-2a5 5 0 0 0-10 0v2M14 8a3 3 0 1 1-6 0 3 3 0 0 1 6 0Zm3-2a3 3 0 0 1 0 6m1 3a4 4 0 0 1 3 4',
    chat:'M5 4h14a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H9l-5 4v-4a2 2 0 0 1-1-2V6a2 2 0 0 1 2-2Z',
    bot:'M12 3v3M6 7h12a3 3 0 0 1 3 3v7a3 3 0 0 1-3 3H6a3 3 0 0 1-3-3v-7a3 3 0 0 1 3-3ZM8 12v2m8-2v2',
    search:'M20 20l-5-5m2-5a7 7 0 1 1-14 0 7 7 0 0 1 14 0',
    sidebar:'M5 4h14a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2Zm5 0v16',
    export:'M12 15V3m-4 4 4-4 4 4M4 12v7a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-7'
  };
  function drawIcon(button,key){
    const svg=document.createElementNS('http://www.w3.org/2000/svg','svg');
    svg.setAttribute('viewBox','0 0 24 24');svg.classList.add('bs-line-icon');svg.setAttribute('aria-hidden','true');
    const path=document.createElementNS(svg.namespaceURI,'path');path.setAttribute('d',glyphs[key]);svg.append(path);button.append(svg);
  }
  drawIcon(document.querySelector('#bots-app .space-bot-mark'),'bot');
  drawIcon(document.querySelector('.app-rail a[href="#bots"]'),'bot');
  async function api(path,body){
    const r=await fetch('/api/'+path,{cache:'no-store',...(body===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json','X-Notes-Client':'local'},body:JSON.stringify(body)})});
    if(!r.ok){const error=Error((await r.json().catch(()=>({}))).detail||'연결을 확인해 주세요.');error.status=r.status;throw error}return r.json();
  }
  const project=()=>window.deskExtras.current().project;
  const root=el('section','bs-screen'), roster=el('section','bs-roster'),toggle=btn('봇',()=>switchMode(!enabled),'bs-switch');
  root.hidden=roster.hidden=true;desk.append(root);footer.before(roster);footer.prepend(toggle);paintModeSwitch(false);
  let savedSections=[],bots=[chief],active,owner='',generation=0,enabled=false,run=null,ready=false,submitting=false,timer,options={},memory={},currentTurns=[];
  const pendingFiles=new Map(), lookup=id=>bots.find(b=>b.id===id);
  const top=el('header','bs-head'), messages=el('div','bs-log'),compose=el('form','bs-compose'),box=el('textarea'),attachments=el('div','bs-files'),status=el('p','bs-status');
  box.rows=1;box.maxLength=3000;box.placeholder='봇에게 메시지 보내기';box.setAttribute('aria-label',box.placeholder);
  status.setAttribute('role','status');
  const file=el('input');file.type='file';file.multiple=true;file.hidden=true;
  const attach=icon('＋','파일 첨부',()=>file.click()), send=btn('↑',()=>submit(),'bs-send');send.setAttribute('aria-label','보내기');
  compose.append(attach,box,send,file);root.append(top,messages,status,attachments,compose);
  function report(e){const d=document.querySelector('.bs-dialog[open]:last-of-type .bs-error');(d||status).textContent=e.message||String(e)}
  function slot(){return owner+'/'+active?.id}
  function viewPath(){return 'personal/bots/'+active.id+'/'+encodeURIComponent(owner)}
  function draftKey(){return 'bot-compose:'+slot()}
  box.oninput=()=>{sessionStorage.setItem(draftKey(),box.value);controls();};
  file.onchange=()=>{pendingFiles.set(slot(),[...(pendingFiles.get(slot())||[]),...file.files]);file.value='';paintFiles()};
  function paintFiles(){controls();attachments.replaceChildren();for(const f of pendingFiles.get(slot())||[])attachments.append(btn(f.name+' ×',()=>{pendingFiles.set(slot(),pendingFiles.get(slot()).filter(x=>x!==f));paintFiles()}))}
  function mark(b,size=34){
    const n=el('span','bs-avatar');
    if(b.members?.length){n.classList.add('bs-composite');for(const id of b.members.slice(0,4)){const m=lookup(id);if(m)n.append(art.draw(id,m.options,size/2))}}
    else n.append(art.draw(b.id,b.options,size));
    n.style.width=n.style.height=size+'px';return n;
  }
  const previews=new Map();
  let rosterState={};
  const marked=(flag,id)=>rosterState[flag]?.includes(id)===true;
  const mainBot=()=>lookup(rosterState.main)||chief;
  function row(b){
    const n=btn('',()=>open(b),'bs-row'),caption=el('span','bs-caption');
    caption.append(el('span','',b.name));n.setAttribute('aria-label',b.name);n.title=b.name;
    if(b.id!=='chief'){
      const preview=previews.get(project()+'/'+b.id)||window.deskExtras.botPreview?.('bot-'+b.id);
      if(preview)caption.append(el('small','',preview));
    }
    n.dataset.manualOrderId=b.id;n.draggable=b.id!=='chief'&&b.id!==mainBot().id;
    n.classList.toggle('bs-unread',marked('unread',b.id));
    if(marked('pinned',b.id))caption.append(el('small','bs-pin','고정됨'));
    n.append(mark(b),caption);n.setAttribute('aria-current',String(active?.id===b.id));return n;
  }
  const create=icon('＋','봇 대화 및 섹션 추가',choose);
  create.classList.add('bs-add');
  const find=icon('','봇 검색',()=>setSearch(search.hidden));
  drawIcon(find,'search');find.classList.add('bs-find');find.setAttribute('aria-expanded','false');
  const expand=icon('','봇 목록 접기',()=>layout.dispatchEvent(new Event('bot-toggle-width')));
  expand.setAttribute('aria-expanded','true');drawIcon(expand,'sidebar');expand.classList.add('bs-expand');
  brand.after(find,create,expand);
  const quickAdd=icon('＋',create.title,choose);
  quickAdd.classList.add('bs-quick-add');toggle.after(quickAdd);
  const search=el('input','bs-search');
  search.id='bs-contact-search';search.hidden=true;find.setAttribute('aria-controls',search.id);
  search.type='search';search.placeholder='이름 또는 섹션 검색';search.setAttribute('aria-label',search.placeholder);
  const contacts=el('div','bs-contacts');
  roster.append(search,contacts);
  search.oninput=paintContacts;
  function setSearch(show){
    search.hidden=!show;find.setAttribute('aria-expanded',String(show));
    if(show)search.focus();else{search.value='';find.focus()}
    paintContacts();
  }
  search.onkeydown=e=>{if(e.key==='Escape'){e.preventDefault();e.stopPropagation();setSearch(false)}};
  new MutationObserver(()=>{
    const compact=drawer.classList.contains('bs-compact');
    expand.title=compact?'봇 목록 펼치기':'봇 목록 접기';expand.setAttribute('aria-label',expand.title);expand.setAttribute('aria-expanded',String(!compact));
    if(compact&&!search.hidden){
      search.hidden=true;search.value='';find.setAttribute('aria-expanded','false');paintContacts();
    }
  }).observe(drawer,{attributes:true,attributeFilter:['class']});
  function paintContacts(){
    const query=search.hidden?'':search.value.trim().toLocaleLowerCase();
    const matches=b=>(b.name+' '+(b.options?.section||'')).toLocaleLowerCase().includes(query);
    contacts.replaceChildren();
    const mainItem=mainBot();
    if(matches(mainItem)){
      const main=row(mainItem);main.classList.add('bs-chief');main.firstChild.replaceWith(mark(mainItem,50));
      contacts.append(main);
    }
    const sections=new Map(savedSections.map(name=>[name,[]]));
    const rank=new Map((rosterState.order||[]).map((id,i)=>[id,i]));
    const visible=bots.filter(b=>b.id!==mainItem.id&&!marked('hidden',b.id)&&matches(b));
    visible.sort((a,b)=>Number(marked('pinned',b.id))-Number(marked('pinned',a.id))||(rank.get(a.id)??Infinity)-(rank.get(b.id)??Infinity));
    for(const b of visible){
      const section=b.options?.section||'';
      if(!sections.has(section))sections.set(section,[]);
      sections.get(section).push(b);
    }
    if(!sections.has('')&&sections.size)sections.set('',[]);
    for(const [section,items] of sections){
      const title=section||'미분류';
      if(!items.length&&query&&!title.toLocaleLowerCase().includes(query))continue;
      const group=el('details','bs-section'),key='bot-section:'+title;
      group.open=!!query||localStorage.getItem(key)!=='closed';
      group.ontoggle=()=>{if(!query&&group.isConnected)localStorage.setItem(key,group.open?'open':'closed')};
      const label=el('summary');label.append(el('span','',title),el('small','',String(items.length)));
      label.dataset.botSection=section;label.classList.add('bt-section-header');label.draggable=true;
      group.append(label,...items.map(row));contacts.append(group);
    }
    if(!contacts.childElementCount)contacts.append(el('p','bs-empty-result','검색 결과가 없어요.'));
  }
  function paintRoster(){
    paintContacts();
  }
  async function refresh(){const [items,sections,state]=await Promise.all([window.personalBots.list(),api('personal/bot-sections'),api('personal/bot-roster')]);bots=[chief,...items];savedSections=sections;rosterState=state;if(active&&lookup(active.id)){active=lookup(active.id);options=active.options||{};paintHead()}paintRoster()}
  function paintModeSwitch(on){
    const label=on?'채팅으로 전환':'봇으로 전환';
    toggle.setAttribute('aria-label',label);toggle.title=label;
    toggle.replaceChildren();drawIcon(toggle,on?'chat':'bot');toggle.append(el('span','',label));
  }
  function mode(on){
    enabled=on;layout.classList.toggle('bs-mode',on);desk.classList.toggle('bs-mode',on);
    roster.hidden=root.hidden=!on;brand.textContent=on?'봇':chatTitle;
    paintModeSwitch(on);if(!inBotApp)localStorage.setItem('desk-bot-sidebar',on?'bots':'chat');
  }
  async function switchMode(on){
    if(!on){
      if(inBotApp){
        localStorage.setItem('desk-bot-sidebar','chat');
        location.hash='agent';
      }
      ++generation;clearTimeout(timer);mode(false);
      const t=window.deskExtras.current().thread;if(t?.startsWith('bot-')){const other=window.deskExtras.threads().find(([id])=>!id.startsWith('bot-'));window.deskExtras.newIn('@workspace','',other?.[0]);}
      return}
    const token=++generation, route=location.hash;
    mode(true);await refresh();
    if(!enabled||generation!==token||location.hash!==route)return;
    const last=sessionStorage.getItem('bs-last:'+project());
    await open((!marked('hidden',last)&&lookup(last))||mainBot(),false);
  }
  function dialog(label){
    const d=el('dialog','bs-dialog');d.setAttribute('aria-label',label);
    const head=el('header','bs-dialog-head');
    const close=icon('','닫기',()=>d.close());
    close.classList.add('bs-dialog-close');
    drawIcon(close,'close');
    head.append(el('strong','',label),close);
    const body=el('div','bs-dialog-body'),error=el('p','bs-error');error.setAttribute('role','alert');
    d.append(head,body,error);document.body.append(d);d.onclose=()=>d.remove();d.showModal();return {d,body,error};
  }
  function choose(){
    const {d,body}=dialog('대화 시작');
    d.classList.add('bs-picker');
    const query=el('input');query.type='search';query.placeholder='대화 상대 검색';
    const recipient=field('받는 사람',query);
    d.querySelector('header strong').replaceWith(recipient);
    const list=el('div','bs-picker-list');body.append(list);
    function add(label,graphic,action){
      const item=btn('',()=>{d.close();return action()},'bs-picker-row');
      item.append(graphic,el('span','',label));list.append(item);
    }
    function render(){
      list.replaceChildren();
      const term=query.value.trim().toLocaleLowerCase();
      for(const [label,key,action] of [['새 봇 만들기','plus',()=>edit(null)],['새 섹션','section',newSection],['그룹 대화 만들기','group',()=>edit(null,true)]]){
        if(!label.includes(term))continue;
        const graphic=el('span','bs-picker-icon');drawIcon(graphic,key);add(label,graphic,action);
      }
      for(const bot of bots){
        if(bot.name.toLocaleLowerCase().includes(term))add(bot.name,mark(bot,23),()=>open(bot));
      }
      if(!list.childElementCount)list.append(el('p','bs-empty-result','검색 결과가 없어요.'));
    }
    query.oninput=render;render();
  }
  function newSection(){
    const {d,body,error}=dialog('새 섹션');
    const form=el('form','bs-field'),name=el('input');
    name.required=true;name.maxLength=60;
    const save=el('button','bs-primary','섹션 만들기');save.type='submit';
    form.append(field('섹션 이름',name),save);body.append(form);
    form.onsubmit=async event=>{
      event.preventDefault();
      const title=name.value.trim();
      if(!title){error.textContent='섹션 이름을 입력하세요.';return}
      if(title==='미분류'||savedSections.includes(title)||bots.slice(1).some(b=>b.options?.section===title)){
        error.textContent='이미 있는 섹션이에요.';return;
      }
      save.disabled=true;
      try{await api('personal/bot-sections',{name:title});search.value='';await refresh();d.close()}
      catch(e){error.textContent=e.message}finally{save.disabled=false}
    };
  }
  async function open(item,close=true){
    if(submitting){status.textContent='메시지를 보내는 중이에요.';return}
    mode(true);if(!inBotApp)location.hash='agent';document.querySelector('.pm-page')?.setAttribute('hidden','');
    if(close && drawer.open && !desk.classList.contains('sidebar-docked'))drawer.close();
    const token=++generation;clearTimeout(timer);owner=project();active=lookup(item.id)||item;run=null;ready=false;submitting=false;currentTurns=[];options=active.options||{};memory={};
    sessionStorage.setItem('bs-last:'+owner,item.id);box.value=sessionStorage.getItem(draftKey())||'';paintFiles();messages.replaceChildren();status.textContent='';paintHead();paintRoster();controls();
    try{for(const flag of ['unread','hidden'])if(marked(flag,item.id)){await api('personal/bot-roster',{type:flag,source:item.id,value:false});rosterState[flag]=rosterState[flag].filter(id=>id!==item.id)}
      if(token!==generation)return;paintContacts();await api('personal/apps/'+item.id+'/bind',{project:owner});if(token!==generation)return;await reload(token);}
    catch(e){if(token===generation)report(e)}
  }
  function paintHead(){
    const profile=btn('',details,'bs-profile');
    profile.setAttribute('aria-label',active.name+' 프로필 열기');
    profile.append(mark(active,28),el('strong','',active.name));
    top.replaceChildren(profile);
    box.placeholder=active.name+'에게 메시지 보내기';
  }
  function controls(){send.textContent=run&&!box.value.trim()?'':'↑';send.classList.toggle('bs-stop',Boolean(run&&!box.value.trim()));send.setAttribute('aria-label',run?'답변 중지':'보내기');send.disabled=!ready||submitting||(!run&&!box.value.trim()&&!pendingFiles.get(slot())?.length);}
  function bubble(role,text,before=null){messages.querySelector('.bs-welcome')?.remove();const n=el('article','bs-bubble '+role,text);
    if(role==='answer' && window.deskCitations)window.deskCitations(n,[]);messages.insertBefore(n,before);return n}
  function displayTurn(t,before=null){
    bubble('question',t.question,before);
    const n=bubble('answer',t.answer,before);
    if(t.artifact){const a=el('a','bs-download',t.filename);a.href='/api/study-workspace/artifacts/'+encodeURIComponent(t.artifact);n.append(a)}
  }
  async function reload(token,incremental=false){
    const path=viewPath();
    messages.querySelector('[data-pending-question]')?.remove();
    if(incremental && currentTurns.length){
      let more=true;
      while(more){
        const page=await api(path+'/messages?after='+currentTurns.at(-1).id);
        if(token!==generation)return;
        for(const t of page.turns){displayTurn(t);currentTurns.push(t)}
        more=page.more;
      }
      run=null;
    }else{
      const s=await api(path+'?compact=true');if(token!==generation)return;
      ready=true;options=s.options;active.options=options;memory=s.memory;currentTurns=s.turns;run=s.run;
      paintHead();messages.replaceChildren();
      for(const t of currentTurns)displayTurn(t);
      if(currentTurns.length===40){
        const more=btn('이전 대화 보기',async()=>{
          more.disabled=true;
          try{
            const page=await api(path+'/messages?before='+currentTurns[0].id);
            if(token!==generation)return;
            const height=messages.scrollHeight,top=messages.scrollTop;
            const next=more.nextSibling;
            for(const t of page.turns)displayTurn(t,next);
            currentTurns.unshift(...page.turns);if(!page.more)more.remove();
            messages.scrollTop=top+messages.scrollHeight-height;
          }finally{more.disabled=false}
        });messages.prepend(more);
      }
      if(!currentTurns.length&&!run){const empty=el('div','bs-welcome');empty.append(mark(active,64),el('strong','',active.name+' · 새 대화'));messages.append(empty)}
      if(run){bubble('question',run.question).dataset.pendingQuestion='';watch(token,run.id)}
    }
    const latest=currentTurns.at(-1);
    if(latest){previews.set(slot(),(latest.answer||latest.question).slice(0,100));paintContacts()}
    messages.scrollTop=messages.scrollHeight;controls();
  }
  async function watch(token,id){
    try{const s=await api('study-workspace/runs/'+id);if(token!==generation)return;
      if(location.hash==='#agent')window.deskDeliverPanels(id,s);
      if(!['running','waiting','queued'].includes(s.state)){status.textContent=s.error||'';await reload(token);return}
      status.textContent=s.stage?.replace(/^Pi가\s+/i,'')||'작업 중';
    }catch(e){if(token!==generation)return;if(e.status===404){run=null;ready=false;controls();messages.replaceChildren();status.textContent='봇 또는 작업이 삭제됐어요.';await refresh();return}report(e)}
    timer=setTimeout(()=>watch(token,id),1000);
  }
  function encode(f){return new Promise((ok,no)=>{const reader=new FileReader();reader.onerror=()=>no(Error('파일을 읽을 수 없어요.'));reader.onload=()=>ok({name:f.name,data:reader.result.split(',')[1]});reader.readAsDataURL(f)})}
  async function submit(){
    if(!ready||submitting||!active)return;
    if(run&&!box.value.trim()&&!pendingFiles.get(slot())?.length){await api('study-workspace/runs/'+run.id+'/stop',{});return}
    const text=box.value.trim(),files=pendingFiles.get(slot())||[];
    if(!text&&!files.length)return;
    if(files.length>12||files.some(f=>f.size>20*1024*1024)||files.reduce((sum,f)=>sum+f.size,0)>40*1024*1024)throw Error('첨부는 12개, 파일당 20MB, 합계 40MB까지 선택하세요.');
    const token=generation,id=crypto.randomUUID(),question=text||files.map(f=>f.name).join(', '),thread='bot-'+active.id;
    const sentSlot=slot(),sentDraft=draftKey();
    const target={project:owner,thread,course:'@workspace',question,model:options.model||'',effort:options.effort||''};
    target.enqueue=true;window.roostWorkflow.bindRevision(target);
    submitting=true;controls();
    try{const payload={...target,web_context:window.deskWebContext?.(),files:await Promise.all(files.map(encode))};const item={key:id,body:payload};await window.roostWorkflow.accept(item,()=>api('study-workspace/runs/'+item.key,payload));sessionStorage.removeItem(sentDraft);pendingFiles.delete(sentSlot);if(token!==generation)return;
      window.roostWorkflow.sent(target);if(run){box.value='';clearTimeout(timer);await reload(token);return}
      run={id:item.key,question};box.value='';sessionStorage.removeItem(draftKey());pendingFiles.delete(slot());paintFiles();bubble('question',question).dataset.pendingQuestion='';messages.scrollTop=messages.scrollHeight;watch(token,item.key);
    }finally{submitting=false;if(token===generation)controls()}
  }
  compose.onsubmit=e=>{e.preventDefault();submit().catch(report)};
  box.onkeydown=e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.isComposing&&e.keyCode!==229){e.preventDefault();compose.requestSubmit()}};
  function field(label,control){const l=el('label','bs-field',label);l.append(control);return l}
  function select(values,selected){const n=el('select');for(const [value,label] of values)n.add(new Option(label,value));n.value=selected||'';return n}
  function edit(item,group=false,afterSave){
    const {d,body,error}=dialog(item?'봇 설정':group?'새 그룹 대화':'새 봇');
    const opts={...(item?.options||{})},name=el('input'),guide=el('textarea'),section=el('input');name.value=item?.name||'';guide.value=item?.guide||'';section.value=opts.section||'';section.placeholder='기존 섹션 선택 또는 새 이름 입력';const suggestions=el('datalist');suggestions.id='bs-section-names';for(const label of new Set([...savedSections,...bots.map(b=>b.options?.section).filter(Boolean)]))suggestions.append(new Option(label));section.setAttribute('list',suggestions.id);body.append(suggestions);guide.rows=3;name.maxLength=section.maxLength=60;
    const identity=item?.id||crypto.randomUUID(),look=art.look(identity,opts),preview=el('div','bs-portrait');
    const chooser=el('details','bs-look'),shapeGrid=el('div','bs-shapes'),swatches=el('div','bs-colors');
    chooser.append(el('summary','','캐릭터와 색상'),shapeGrid,swatches);
    function draw(){
      preview.replaceChildren(art.draw(identity,look,80));shapeGrid.replaceChildren();swatches.replaceChildren();
      for(const shape of art.shapes){
        const n=icon('',shape,()=>{look.shape=shape;draw()});n.append(art.draw(identity,{shape,color:look.color},30));n.setAttribute('aria-pressed',String(shape===look.shape));shapeGrid.append(n)
      }
      for(const color of art.colors){
        const n=icon('',color,()=>{look.color=color;draw()});n.append(art.draw(identity,{shape:'squircle',color},24));n.setAttribute('aria-pressed',String(color===look.color));swatches.append(n)
      }
    }
    draw();body.append(preview,chooser,field('이름',name),field('역할과 지침',guide),field('섹션',section));
    const checks=new Map();if(group||item?.members?.length){const list=el('fieldset','bs-members');list.append(el('legend','','그룹 멤버'));
      for(const b of bots.slice(1).filter(b=>b.id!==item?.id)){const check=el('input');check.type='checkbox';check.checked=item?.members?.includes(b.id)||false;checks.set(b.id,check);const l=el('label');l.append(check,mark(b,24),el('span','',b.name));list.append(l)}body.append(list)}
    const save=btn(item?'저장':group?'그룹 만들기':'봇 만들기',async()=>{
      const label=name.value.trim(),members=[...checks].filter(([,c])=>c.checked).map(([id])=>id);
      if(!label){error.textContent='이름을 입력하세요.';name.focus();return}
      if((group||item?.members?.length)&&!members.length){error.textContent='그룹 멤버를 선택하세요.';return}
      save.disabled=true;
      try{let b=item;const instructions=guide.value.trim()||'사용자의 요청을 돕는다.';
        const appearance={...opts,shape:look.shape,color:look.color,section:section.value.trim()};
        if(b){await api('personal/apps/'+b.id+'/profile',{name:label,guide:instructions,members,options:appearance})}
        else b=await api('personal/apps',{kind:'bot',name:label,value:instructions,members,options:appearance});
        await refresh();d.close();if(afterSave)await afterSave();else await open(lookup(b.id));
      }catch(e){error.textContent=e.message}finally{save.disabled=false}
    },'bs-primary');body.append(save);
    if(item&&item.id!=='chief')body.append(btn(item.members?.length?'그룹 삭제':'봇 삭제',()=>deleteBot(item,d),'bs-danger'));
  }
  function deleteBot(item,parent){
      const confirm=dialog('삭제 확인');
      const cancel=btn('취소',()=>confirm.d.close(),'bs-setting');
      const remove=btn('삭제',async()=>{
        remove.disabled=true;
        try{
          const res=await fetch('/api/personal/apps/'+encodeURIComponent(item.id)+'?confirm_history=true',{method:'DELETE',headers:{'X-Notes-Client':'local'}});
          if(!res.ok)throw Error('삭제하지 못했어요. 다시 시도해 주세요.');
          confirm.d.close();parent?.close();await refresh();if(active?.id===item.id)await open(mainBot(),false);
        }finally{remove.disabled=false}
      },'bs-danger');
      const actions=el('div','bs-pair');actions.append(cancel,remove);
      confirm.body.append(el('p','','«'+item.name+'»과 모든 워크스페이스의 대화·첨부·기억·예약을 삭제할까요? 진행 중인 봇 작업도 중지돼요.'),actions);
  }
  async function rosterAction(action){
    await api('personal/bot-roster',action);await refresh();
  }
  function renameEntry(source,name,section){
    const {d,body,error}=dialog(section?'섹션 이름 변경':'봇 이름 변경');
    const form=el('form','bs-field'),input=el('input'),save=el('button','bs-primary','저장');
    input.value=name;input.maxLength=60;input.required=true;form.append(field('이름',input),save);body.append(form);
    form.onsubmit=async e=>{
      e.preventDefault();save.disabled=true;
      try{if(input.value.trim()!==name)await rosterAction({type:section?'renameSection':'rename',source,name:input.value});d.close()}
      catch(err){error.textContent=err.message}finally{save.disabled=false}
    };
  }
  let menu=null;
  function closeMenu(){menu?.remove();menu=null}
  function showActions(node,x,y){
    closeMenu();
    const id=node.dataset.manualOrderId,b=lookup(id),section=node.dataset.botSection;
    if(!b&&!section)return;
    menu=el('div','bs-context');menu.setAttribute('role','menu');
    const add=(label,action,danger=false)=>{
      const n=btn(label,()=>{closeMenu();return action()},danger?'bs-danger':'');n.setAttribute('role','menuitem');menu.append(n);
    };
    if(b){
      const flag=(key,on,off)=>add(marked(key,id)?off:on,()=>rosterAction({type:key,source:id,value:!marked(key,id)}));
      if(b!==mainBot())flag('pinned','고정','고정 해제');
      flag('unread','읽지 않음으로 표시','읽음으로 표시');
      if(id!=='chief'){
        add('이름 변경',()=>renameEntry(id,b.name,false));
        add('편집',()=>edit(b,!!b.members?.length));
        add('복제',async()=>{
          const clone=await api('personal/apps',{kind:'bot',name:b.name.slice(0,55)+' 사본',value:b.guide,members:b.members,options:b.options});
          await refresh();await open(lookup(clone.id));
        });
      }
      if(id!==mainBot().id)add('대표 봇으로 설정',()=>rosterAction({type:'main',source:id}));
      add('대화 ID 복사',()=>navigator.clipboard.writeText('bot-'+id));
      if(id!==mainBot().id)add('사이드바에서 숨기기',()=>rosterAction({type:'hidden',source:id,value:true}));
      if(id!=='chief')add('삭제',()=>deleteBot(b),true);
    }else{
      add('이름 변경',()=>renameEntry(section,section,true));
      add('섹션 삭제',()=>{
        const {d,body}=dialog('섹션 삭제');
        body.append(el('p','','«'+section+'» 섹션을 삭제하고 안에 있는 봇과 그룹을 미분류로 옮길까요?'));
        const actions=el('div','bs-pair');
        actions.append(btn('취소',()=>d.close()),btn('섹션 삭제',async()=>{await rosterAction({type:'deleteSection',source:section});d.close()},'bs-danger'));
        body.append(actions);
      },true);
    }
    drawer.append(menu);
    const rect=menu.getBoundingClientRect();
    menu.style.left=Math.max(4,Math.min(x,innerWidth-rect.width-4))+'px';
    menu.style.top=Math.max(4,Math.min(y,innerHeight-rect.height-4))+'px';
  }
  const sourceSelector='[data-manual-order-id],summary[data-bot-section]';
  roster.addEventListener('contextmenu',e=>{
    const node=e.target.closest(sourceSelector);if(!node)return;
    e.preventDefault();showActions(node,e.clientX,e.clientY);
  });
  document.addEventListener('pointerdown',e=>{if(menu&&!menu.contains(e.target))closeMenu()},true);
  document.addEventListener('keydown',e=>{if(menu&&e.key==='Escape'){e.preventDefault();e.stopImmediatePropagation();closeMenu()}},true);
  drawer.addEventListener('close',closeMenu);
  installBotTouchOrder(contacts,()=>({dispatch:action=>rosterAction(action).catch(report),closeMenu}));
  let moving=null,indicator=null;
  function clearDrop(){indicator?.removeAttribute('data-order-drop');indicator=null}
  roster.addEventListener('dragstart',e=>{
    const node=e.target.closest(sourceSelector);if(!node?.draggable)return;
    moving=node;closeMenu();e.dataTransfer.effectAllowed='move';e.dataTransfer.setData('text/plain',node.textContent);
  });
  function destination(e){
    return moving ? rosterDrop(contacts,moving,e.clientX,e.clientY) : null;
  }
  roster.addEventListener('dragover',e=>{clearDrop();const hit=destination(e);if(hit){e.preventDefault();indicator=hit.node;indicator.dataset.orderDrop=hit.mark}});
  roster.addEventListener('drop',e=>{const hit=destination(e);clearDrop();moving=null;if(hit){e.preventDefault();rosterAction(hit.action).catch(report)}});
  roster.addEventListener('dragend',()=>{clearDrop();moving=null});
  async function details(){
    const b=active,projectId=owner,path=viewPath(),{d,body,error}=dialog('프로필');
    d.classList.add('bs-profile-dialog');
    const portrait=el('div','bs-portrait');portrait.append(mark(b,76),el('h2','',b.name));body.append(portrait);
    const tabs=el('nav','bs-tabs'),panel=el('div','bs-dialog-body'),web=el('div','bs-dialog-body'),computer=el('div','bs-dialog-body');
    const pages=[['상세',panel],['브라우저',web],['컴퓨터',computer]];
    function activate(target){for(const [,page] of pages)page.hidden=page!==target;[...tabs.children].forEach((button,i)=>button.setAttribute('aria-pressed',String(pages[i][1]===target)))}
    pages.forEach(([label,page])=>tabs.append(btn(label,()=>activate(page))));activate(panel);body.append(tabs,panel,web,computer);
    const actions=d.querySelector('.bs-dialog-head');actions.classList.add('bs-profile-head');
    actions.querySelector('strong').remove();
    const model=select([['','기본 모델']],''),effort=select([['','기본값'],['low','낮음'],['medium','보통'],['high','높음']],options.effort);
    const s=await api(path+'?profile=true');if(!d.open)return;
    actions.lastChild.before(icon('⚙','봇 설정',()=>{
      const settings=dialog('봇 설정');
      settings.body.append(field('추론 수준',effort));
      if(b.id!=='chief')settings.body.append(btn('캐릭터와 역할 편집',()=>{settings.d.close();d.close();edit(b,!!b.members?.length)},'bs-setting'));
    }));
    panel.append(field('모델',model));model.disabled=true;
    api('study-workspace/models').then(v=>{for(const m of v.models)model.add(new Option(m.displayName||m.name||m.id,m.id));if(s.options.model&&![...model.options].some(o=>o.value===s.options.model))model.add(new Option(s.options.model,s.options.model));model.value=s.options.model||'';model.disabled=false}).catch(e=>error.textContent=e.message);
    const change=async()=>{try{const next={...s.options,model:model.disabled?s.options.model||'':model.value,effort:effort.value};await api('personal/bots/'+b.id+'/appearance',next);Object.assign(s.options,next);b.options=next;if(active?.id===b.id && projectId===owner)options=next;}catch(e){error.textContent=e.message}};
    function permission(container,key,label){
      const control=el('input');control.type='checkbox';control.checked=s.options[key]!==false;
      const line=el('label','bs-permission');line.append(el('span','',label),control);container.append(line);
      control.onchange=async()=>{control.disabled=true;try{const next={...s.options,[key]:control.checked};await api('personal/bots/'+b.id+'/appearance',next);Object.assign(s.options,next);b.options=next;if(active?.id===b.id)options=next}catch(e){control.checked=!control.checked;error.textContent=e.message}finally{control.disabled=false}};
    }
    permission(web,'browser','브라우저 도구 허용');permission(computer,'compute','계산·작업공간 도구 허용');
    web.append(el('strong','','이 대화에서 열어 본 링크'));
    if(!s.links?.length)web.append(el('small','','아직 열린 링크가 없어요.'));
    for(const url of s.links||[]){if(!url.startsWith('https://'))continue;const a=el('a','bs-output',url);a.href=url;a.target='_blank';a.rel='noopener noreferrer';web.append(a)}
    model.onchange=effort.onchange=change;
    const folder=el('details','bs-memory');folder.append(el('summary','','봇 전용 작업 폴더'),el('small','bs-path',s.folder));const folderField=el('div','bs-field');folderField.append(el('span','','작업 폴더'),folder);panel.append(folderField);
    const mem=el('details','bs-memory');
    function paintMemory(){
      const heading=el('summary','bs-setting-line');heading.append(el('span','',Object.keys(s.memory).length+'개 항목'),el('small','','관리 ›'));mem.replaceChildren(heading);
      for(const [key,value] of Object.entries(s.memory)){
        const p=el('div','bs-note');p.append(el('strong','',key),el('p','',value),btn('편집',()=>note(key,value)),btn('삭제',async()=>{await api(path+'/memory',{op:'remove',key});delete s.memory[key];paintMemory()}));mem.append(p)
      }
      mem.append(btn('＋ 기억 추가',()=>note('',''),'bs-setting'));
    }
    function note(key,value){
      const modal=dialog('기억 편집'),name=el('input'),text=el('textarea');name.value=key;name.readOnly=!!key;text.value=value;text.rows=4;
      modal.body.append(field('항목',name),field('내용',text),btn('저장',async()=>{
        const k=name.value.trim(),v=text.value.trim();await api(path+'/memory',{op:'set',key:k,value:v});s.memory[k]=v;modal.d.close();paintMemory();
      },'bs-primary'));
    }
    paintMemory();
    const memoryField=el('div','bs-field');memoryField.append(el('span','','기억'),mem);
    const usage=el('div','bs-field'),amount=el('div','bs-setting-line');
    amount.append(el('span','',b.name),el('span','',s.usage?.calls?s.usage.tokens.toLocaleString()+' 토큰 · 캐시 적중 '+s.usage.hit+'%':'집계된 호출 없음'));
    usage.append(el('span','','사용량'),amount);panel.append(memoryField,usage);
    const schedules=el('details','bs-memory');panel.append(schedules);
    function paintSchedules(){
      schedules.replaceChildren(el('summary','','예약 작업　'+s.schedules.length+'개'));
      for(const job of s.schedules){const line=el('article','bs-note');line.append(el('strong','','매일 '+job.at+' (한국 시간)'),el('p','',job.prompt),el('small','','다음 실행 '+new Date(job.due*1000).toLocaleString('ko-KR')+' · '+(job.last_state?window.roostWorkflow.label(job.last_state):'첫 실행 전')),el('p','',job.last_answer||''),btn('예약 삭제',async()=>{
        const result=await fetch('/api/'+path+'/schedules/'+job.id,{method:'DELETE',headers:{'X-Notes-Client':'local'}});if(!result.ok)throw Error('예약 삭제 실패');s.schedules=s.schedules.filter(j=>j.id!==job.id);paintSchedules()
      }));schedules.append(line)}
      schedules.append(btn('＋ 예약 추가',()=>{
        const modal=dialog('예약 작업'),time=el('input'),prompt=el('textarea');time.type='time';time.value='09:00';prompt.rows=3;
        const save=btn('예약 저장',async()=>{save.disabled=true;try{await api(path+'/schedules',{at:time.value,prompt:prompt.value});s.schedules=(await api(path)).schedules;modal.d.close();paintSchedules()}finally{save.disabled=false}},'bs-primary');
        modal.body.append(field('매일 실행할 시각 (한국 시간)',time),field('맡길 작업',prompt),save)
      },'bs-setting'));
    }
    paintSchedules();
    const outputs=s.outputs,files=el('details','bs-memory');files.append(el('summary','','작업 파일　'+outputs.length+'개'));
    for(const t of outputs){const a=el('a','bs-output',t.filename);a.href='/api/study-workspace/artifacts/'+encodeURIComponent(t.artifact);files.append(a)}
    computer.append(files);const download=icon('','대화 내보내기',async()=>{
      const all=await api(path);
      const data=all.turns.map(t=>'## 나\n'+t.question+'\n\n## '+b.name+'\n'+t.answer).join('\n\n');
      const url=URL.createObjectURL(new Blob([data],{type:'text/markdown;charset=utf-8'}));
      const link=el('a');link.href=url;link.download=b.name+'.md';link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
    });drawIcon(download,'export');actions.lastChild.before(download);
  }
  window.botSidebar={syncWorkflow:async()=>{if(enabled&&ready&&!run)await reload(generation)},leave:()=>enabled&&switchMode(false),openById:async id=>{await refresh();const b=lookup(id);if(b)await open(b)},workflowOwner:()=>enabled&&active?{project:owner,thread:'bot-'+active.id,box,compose}:null,enter:open,create:async afterSave=>{await refresh();edit(null,false,afterSave)},title:thread=>lookup(thread?.replace(/^bot-/,''))?.name};
  drawer.addEventListener('toggle',()=>{if(drawer.open&&enabled)refresh().catch(report)});
  function routeBots(){
    if(location.hash==='#bots'){
      inBotApp=true;
      switchMode(true).catch(report);
      return;
    }
    if(inBotApp){
      ++generation;clearTimeout(timer);
      mode(localStorage.getItem('desk-bot-sidebar')==='bots');
      inBotApp=false;
    }
    if(location.hash==='#agent' && (enabled || localStorage.getItem('desk-bot-sidebar')==='bots')){
      if(!active || !enabled || owner!==project() || !ready)switchMode(true).catch(report);
      else reload(generation,true).catch(report);
    }
  }
  window.addEventListener('hashchange',routeBots);
  routeBots();
})();