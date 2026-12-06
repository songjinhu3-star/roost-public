(() => {
  'use strict';
  const local=['127.0.0.1','localhost'].includes(location.hostname);
  const remote=!local && location.protocol==='https:' && location.hostname.endsWith('.ts.net');
  if(!local && !remote)return;
  const prefix='workspace-pty-tab:';
  const panelToggle=document.getElementById('wp-open');
  const topbar=panelToggle.parentElement;
  function remoteTabs(project){
    const rows=Object.keys(localStorage).filter(key=>key.startsWith(prefix))
      .flatMap(key=>{try{return [JSON.parse(localStorage.getItem(key))]}catch{return []}}).filter(row=>row?.project===project)
      .sort((a,b)=>a.created-b.created);
    const highest=new Map();
    for(const row of rows)if(!row.agentRoot && Number.isInteger(row.tab))
      highest.set(row.task,Math.max(highest.get(row.task)||0,row.tab));
    for(const row of rows)if(!row.agentRoot && !Number.isInteger(row.tab)){
      row.tab=(highest.get(row.task)||0)+1;
      highest.set(row.task,row.tab);
      localStorage.setItem(prefix+row.id,JSON.stringify(row));
    }
    return rows;
  }
  async function registry(project,row,action=''){
    const response=await fetch('/api/remote-terminal-tabs/'+encodeURIComponent(project)+action,row?{
      method:'POST',headers:{'Content-Type':'application/json','X-Notes-Client':'local'},body:JSON.stringify(row)
    }:{cache:'no-store'});
    if(!response.ok){const error=Error('터미널 목록을 동기화하지 못했어요.');error.status=response.status;throw error}
    return response.json();
  }
  async function syncedTabs(project,saved){
    const roots=saved.filter(row=>row.agentRoot);
    for(const row of saved.filter(row=>!row.agentRoot)){
      try{
        await registry(project,{...row,title:window.sidebarActions.meta(project,'task',String(row.task)).title});
        localStorage.removeItem(prefix+row.id);
      }catch(error){
        if(error.status!==400)throw error;
        roots.push(row);
      }
    }
    return [...roots,...await registry(project)];
  }
  let gateway='';
  const drawer=document.querySelector('#workspace-drawer'), desk=document.querySelector('#study-desk');
  const wrap=desk.querySelector('.desk-wrap'), base='/api/workspace-terminals';
  let sessions=[], currentProject='', active, creating=false, generation=0;
  const legacyProfileNames={codex:'Codex',claude:'Claude Code',opencode:'OpenCode',pi:'Pi'};
  const homeTools=document.createElement('div');
  homeTools.className='workspace-home-tools';
  wrap.before(homeTools);
  function placePanelToggle(header=homeTools){
    const host=desk.classList.contains('bs-mode')?topbar:header;
    homeTools.hidden=host!==homeTools;
    if(panelToggle.parentElement!==host)host.append(panelToggle);
  }
  placePanelToggle();
  const views=new Map();
  const selectedTabs=new Map();
  const owner=()=>window.deskExtras?.current().project;

  async function api(path,body){
    const res=await fetch(base+path,{method:body?'POST':'GET',cache:'no-store',
      headers:{'X-Notes-Client':'local','Content-Type':'application/json'},body:body?JSON.stringify(body):undefined});
    if(!res.ok)throw Error((await res.json()).detail||'터미널 요청을 처리할 수 없어요.');
    return res.json();
  }
  function button(label,fn){
    const b=document.createElement('button');b.type='button';b.textContent=label;b.onclick=fn;return b;
  }
  async function refresh(){
    const project=owner(), token=++generation;
    if(!project)return;
    const saved=remoteTabs(project);
    const items=remote?await syncedTabs(project,saved):[...saved.filter(row=>row.agentRoot),...(await api('?project='+encodeURIComponent(project))).map(row=>{
      const task=localStorage.getItem('pty-agent-task:'+row.id);
      return task?{...row,serverTask:row.task,task}:row;
    })];
    if(project!==owner()||token!==generation)return;
    if(project===currentProject && JSON.stringify(items)===JSON.stringify(sessions))return;
    currentProject=project;sessions=items;paint();for(const view of views.values())view.renderTabs();
  }
  function paint(){
    drawer.querySelectorAll('.workspace-terminal-list').forEach(el=>el.remove());
    if(owner()!==currentProject)return;
    const list=drawer.querySelector('.tree-group[aria-label="워크스페이스"] > .sidebar-threads');
    if(!list||list.hidden)return;
    const groups=new Map();
    const shown=new Set();
    const threadIds=new Set(window.deskExtras.threads().map(([id])=>id));
    for(const session of sessions){
      if(shown.has(session.task))continue;
      shown.add(session.task);
      const folder=[...list.querySelectorAll('[data-workspace-folder]')].find(el=>el.dataset.workspaceFolder===session.folder);
      if(folder?.querySelector(':scope > header button')?.getAttribute('aria-expanded')==='false')continue;
      const parent=folder||list;
      if(!groups.has(parent)){
        const rows=document.createElement('div');rows.className='workspace-terminal-list';parent.append(rows);groups.set(parent,rows);
      }
      const root=sessions.find(row=>row.task===session.task && row.agentRoot);
      if(!root){
        const tree=active?.task===session.task?active.tree:storedTree(session.task);
        if(tree && leaves(tree).some(part=>part.agent && threadIds.has(part.agent)))continue;
      }else{
        const primary=primaryThread(root);
        if(window.botSidebar?.title(primary))continue;
        if(primary && threadIds.has(primary)){
          if(!root.listedAsThread){
            root.listedAsThread=true;
            localStorage.setItem(prefix+root.id,JSON.stringify(root));
          }
          continue;
        }
        if(root.listedAsThread || (primary && window.wsView?.isArchived?.(primary)))continue;
      }
      const actions=window.sidebarActions,project=currentProject,id=String(session.task);
      const meta=actions.meta(project,'task',id);
      const filter=JSON.parse(localStorage.getItem('ws.view.@workspace')||'{}').archive||'hide';
      if(meta.archived?filter==='hide':filter==='only')continue;
      const name=session.title||meta.title||(root?'대화 '+root.number:'터미널 작업 '+(session.number??session.task));
      const row=button((meta.archived?'보관 · ':'')+(meta.pinned?'📌 ':'')+name,()=>{
        actions.read(project,'task',id);attach(sessions.find(item=>item.id===selectedTabs.get(session.task))||session);
      });
      row.dataset.task=id;row.title=session.cwd;row.setAttribute('aria-current',String(active?.task===session.task));
      const change=patch=>{actions.save(project,'task',id,patch);paint();};
      function menu(event){
        event.preventDefault();
        actions.show(row,event,{project,id,kind:'task',title:name,pinned:meta.pinned,archived:meta.archived,
          rename:async title=>{if(remote && !root){await registry(project,{task:id,title},'/title');await refresh()}else change({title})},pin:pinned=>change({pinned}),archive:()=>change({archived:!meta.archived}),refresh:paint});
      }
      row.oncontextmenu=menu;
      row.onkeydown=e=>{if(e.key==='ContextMenu'||(e.shiftKey&&e.key==='F10'))menu(e);};
      actions.formatRow(row);actions.decorate(row,project,'task',id);groups.get(parent).append(row);
    }
    for(const container of groups.values())window.sidebarActions.group(container);

  }
  function detach(){
    placePanelToggle();
    for(const view of views.values())view.dispose();
    views.clear();
    active?.board.remove();active=null;wrap.hidden=false;paint();
  }
  async function createRemote(project,folder,task,id=crypto.randomUUID()){
    gateway=await window.workspaceTerminalGateway;
    if(!gateway)throw Error('이 주소에서 PowerShell에 연결할 수 없어요.');
    let rel='';
    if(folder){
      const response=await fetch('/api/study-workspace/folder-view/'+encodeURIComponent(project));
      if(!response.ok)throw Error('작업 폴더를 불러올 수 없어요.');
      rel=(await response.json()).folders.find(item=>item.id===folder)?.rel;
      if(!rel || rel.startsWith('@device/'))throw Error('PC에 등록된 폴더를 선택하세요.');
    }
    const rows=remoteTabs(project), peers=rows.filter(row=>row.task===task);
    const row={id,project,folder,rel,cwd:'C:\\BotWork'+(rel?'\\'+rel:''),
      task:task||id,number:peers[0]?.number??(1+Math.max(0,...rows.map(row=>row.number))),
      tab:1+Math.max(0,...peers.filter(row=>!row.agentRoot).map(row=>row.tab)),created:Date.now(),state:'running'};
    const saved=await registry(project,row);
    if(!saved)throw Error('이미 종료된 터미널입니다.');
    return saved;
  }
  async function create(folder,task,slot,first){
    if(creating)return;
    creating=true;
    const project=owner();
    try{
      const agentRoot=sessions.find(row=>row.task===task && row.agentRoot);
      const serverTask=agentRoot?sessions.find(row=>row.task===task && !row.agentRoot)?.serverTask:task;
      const session=remote?await createRemote(project,folder,task,first?.id):await api('',{project,folder,task:serverTask});
      if(local && agentRoot){
        localStorage.setItem('pty-agent-task:'+session.id,task);
        session.serverTask=session.task;session.task=task;
      }
      if(project!==owner())return;
      if(task && (active?.task!==task || (slot && !views.has(slot)))){await refresh();return;}
      sessions=[...sessions,session];attach(session,slot);
      if(local && first?.text.trim())await api('/'+session.id,{type:'input',data:first.text.replace(/\r?\n/g,'\r')+'\r'});

      await refresh();
    }finally{creating=false;}
  }
  function menu(plus,folder){
    if(window.deskUI.reading())return;
    detach();
    resetMode();
    draftThread=(folder?'ws-'+folder+'-':'')+crypto.randomUUID();
    window.deskExtras.newIn('@workspace',folder,draftThread);
    desk.querySelector('.pm-page')?.setAttribute('hidden','');
  }

  const form=wrap.querySelector('.desk-compose'), input=form.querySelector('textarea');
  const mode=wrap.querySelector('.desk-start-mode'), status=wrap.querySelector('.desk-status');
  let draftThread='', frame=null, pending=false;
  let placeholder=input.placeholder, draftThemeObserver;
  function resetMode(){
    draftThemeObserver?.disconnect();
    if(frame)input.readOnly=false;
    frame?.remove();frame=null;
    if(mode.value==='terminal' || form.classList.contains('command-mode'))input.placeholder=placeholder;
    mode.value='chat';form.classList.remove('command-mode','remote-command');
  }
  function draftFolder(){
    return /^ws-([a-f0-9]{16})-/.exec(window.deskExtras.current().thread)?.[1]||'';
  }
  mode.onchange=async()=>{
    if(mode.value==='chat'){resetMode();return;}
    placeholder=input.placeholder;form.classList.add('command-mode');input.placeholder='명령을 입력하거나 비워 두고 시작하세요';
    if(local)return;
    form.classList.add('remote-command');
    input.readOnly=true;
    const editor=document.createElement('iframe');frame=editor;
    editor.className='terminal-command-editor';editor.title='터미널 명령 입력';
    form.append(editor);
    try{
      const url=await window.workspaceTerminalGateway;
      if(frame!==editor)return;
      if(!url)throw Error('PowerShell에 연결할 수 없어요.');
      const address=new URL(url);gateway=url;address.hash='compose=1';
      function appearance(){
        const send=getComputedStyle(form.querySelector('button.primary'));
        return {background:getComputedStyle(form).backgroundColor,textColor:getComputedStyle(input).color,
          hintColor:getComputedStyle(input,'::placeholder').color,sendBackground:send.backgroundColor,
          sendText:send.color,dark:document.documentElement.dataset.theme==='dark'};
      }
      editor.onload=()=>editor.contentWindow?.postMessage({type:'draft-init',text:input.value,...appearance()},address.origin);
      draftThemeObserver=new MutationObserver(()=>editor.contentWindow?.postMessage({type:'draft-theme',...appearance()},address.origin));
      draftThemeObserver.observe(document.documentElement,{attributes:true,attributeFilter:['data-theme']});
      editor.src=address.href;
    }catch(error){if(frame===editor){resetMode();status.textContent=error.message;}}
  };
  async function submitTerminal(first){
    if(pending||creating)return;
    pending=true;mode.disabled=true;
    try{
      await create(draftFolder(),undefined,undefined,first);
      draftThread='';resetMode();input.value='';
    }catch(error){status.textContent=error.message;frame?.contentWindow?.postMessage({type:'draft-retry'},new URL(gateway).origin);}
    finally{pending=false;mode.disabled=false;}
  }
  window.addEventListener('message',event=>{
    if(!frame || event.source!==frame.contentWindow || !gateway || event.origin!==new URL(gateway).origin)return;
    if(event.data?.type==='draft-ready')frame.classList.add('ready');
    if(event.data?.type==='draft-change')input.value=String(event.data.text).slice(0,3000);
    if(event.data?.type==='draft-submit' && /^[a-f0-9-]{36}$/.test(event.data.id))submitTerminal({id:event.data.id});
  });
  form.addEventListener('submit',event=>{
    if(mode.value==='terminal'){
      event.preventDefault();event.stopImmediatePropagation();
      if(local)submitTerminal({text:input.value});
    }else if(draftThread && (input.value.trim()||form.querySelector('input[type=file]')?.files.length)){
      const thread=draftThread;draftThread='';openThread(owner(),thread).catch(error=>{status.textContent=error.message;});
    }
  },true);
  function options(anchor,entries){
    document.querySelector('.workspace-create-menu')?.remove();
    const pop=document.createElement('div');
    pop.className='workspace-create-menu';pop.setAttribute('popover','auto');
    for(const [label,run] of entries)pop.append(button(label,async()=>{
      pop.hidePopover();try{await run();}catch(e){alert(e.message);}
    }));
    (drawer.contains(anchor)?drawer:desk).append(pop);pop.showPopover();
    const pos=anchor.getBoundingClientRect();
    pop.style.left=Math.max(4,Math.min(pos.left,innerWidth-pop.offsetWidth-4))+'px';
    pop.style.top=Math.max(4,Math.min(pos.bottom,innerHeight-pop.offsetHeight-4))+'px';
    pop.firstChild.focus();pop.ontoggle=e=>{if(e.newState==='closed')pop.remove();};
  }
  function terminalColors(){
    const css=getComputedStyle(document.documentElement);
    const defaults={canvas:'#f8faf7',text:'#23392d',panel:'#f4f7f4',muted:'#536959',line:'#cddbd1',selected:'#dceade'};
    return Object.fromEntries(Object.entries(defaults).map(([name,fallback])=>
      [name,css.getPropertyValue('--theme-'+name).trim()||fallback]));
  }
  function layoutKey(task){return 'pty-layout:'+owner()+':'+task;}
  function saveLayout(){localStorage.setItem(layoutKey(active.task),JSON.stringify(active.tree));}
  function leaves(node){return node.children?node.children.flatMap(leaves):[node];}
  function pointerDrag(handle,onMove,onFinish){
    handle.addEventListener('pointerdown',start=>{
      if(start.button!==0 || !start.isPrimary)return;
      const id=start.pointerId;
      handle.setPointerCapture(id);
      document.body.classList.add('pty-dragging');
      let moved=false;
      function move(event){
        if(event.pointerId!==id)return;
        moved ||= Math.hypot(event.clientX-start.clientX,event.clientY-start.clientY)>4;
        if(moved)onMove(event);
      }
      function end(event){
        if(event.pointerId!==id)return;
        handle.removeEventListener('pointermove',move);
        for(const type of ['pointerup','pointercancel','lostpointercapture'])handle.removeEventListener(type,end);
        document.body.classList.remove('pty-dragging');
        if(handle.hasPointerCapture(id))handle.releasePointerCapture(id);
        if(moved){
          handle.addEventListener('click',block,true);
          setTimeout(()=>handle.removeEventListener('click',block,true),0);
        }
        function block(e){e.stopImmediatePropagation();e.preventDefault();}
        onFinish(event,moved && event.type==='pointerup');
      }
      handle.addEventListener('pointermove',move);
      for(const type of ['pointerup','pointercancel','lostpointercapture'])handle.addEventListener(type,end);
    });
  }
  function position(tree){
    const board=active.board,used=new Set();
    function place(node,x,y,w,h){
      if(!node.children){
        const panel=views.get(node)?.host;
        if(panel)Object.assign(panel.style,{left:x+'%',top:y+'%',width:w+'%',height:h+'%'});
        return;
      }
      const across=node.axis==='row',ratio=node.ratio??0.5;
      let grip=active.grips.get(node);
      function resize(value){
        node.ratio=Math.max(0.1,Math.min(0.9,value));position(active.tree);
      }
      if(!grip){
        grip=document.createElement('div');grip.className='pty-divider '+node.axis;
        grip.tabIndex=0;grip.setAttribute('role','separator');
        grip.setAttribute('aria-label','분할 크기 조절');
        grip.setAttribute('aria-orientation',across?'vertical':'horizontal');
        grip.setAttribute('aria-valuemin','10');grip.setAttribute('aria-valuemax','90');
        pointerDrag(grip,event=>{
          const rect=board.getBoundingClientRect(),bounds=grip.bounds;
          const pos=across?(event.clientX-rect.left)/rect.width:(event.clientY-rect.top)/rect.height;
          resize((pos*100-bounds.start)/bounds.size);
        },()=>{if(active?.board===board)saveLayout();});
        grip.onkeydown=e=>{
          const keys=across?['ArrowLeft','ArrowRight']:['ArrowUp','ArrowDown'];
          if(keys.includes(e.key)){e.preventDefault();resize((node.ratio??0.5)+(e.key===keys[0]?-.05:.05));saveLayout();}
        };
        board.append(grip);active.grips.set(node,grip);
      }
      used.add(node);grip.bounds={start:across?x:y,size:across?w:h};
      grip.setAttribute('aria-valuenow',String(Math.round(ratio*100)));
      Object.assign(grip.style,{left:(across?x+w*ratio:x)+'%',top:(across?y:y+h*ratio)+'%',
        width:across?'8px':w+'%',height:across?h+'%':'8px'});
      place(node.children[0],x,y,across?w*ratio:w,across?h:h*ratio);
      place(node.children[1],across?x+w*ratio:x,across?y:y+h*ratio,across?w*(1-ratio):w,across?h:h*(1-ratio));
    }
    place(tree,0,0,100,100);
    let corner=tree;
    while(corner.children)corner=corner.children[corner.axis==='row'?1:0];
    const header=views.get(corner)?.host.querySelector('header');
    placePanelToggle(header);
    for(const [node,grip] of active.grips)if(!used.has(node)){grip.remove();active.grips.delete(node);}
  }
  new MutationObserver(()=>{
    if(active)position(active.tree);else placePanelToggle();
  }).observe(desk,{attributes:true,attributeFilter:['class']});
  function leaf(id){return {ids:[id],selected:id};}
  function split(slot,axis,before=false){
    const sibling=leaf(null);
    // Keep the existing view bound to its leaf when inserting a branch.
    function replace(node){
      if(node===slot)return {axis,children:before?[sibling,slot]:[slot,sibling]};
      if(node.children)node.children=node.children.map(replace);
      return node;
    }
    if(!views.has(slot))return;
    active.tree=replace(active.tree);
    mountEmpty(sibling);position(active.tree);saveLayout();
    return sibling;
  }
  function removePane(slot){
    function remove(node){
      if(node===slot)return null;
      if(!node.children)return node;
      const rest=node.children.map(remove).filter(Boolean);
      if(rest.length===1)return rest[0];
      node.children=rest;return node;
    }
    views.get(slot)?.dispose();views.delete(slot);
    const tree=remove(active.tree);
    if(!tree){localStorage.removeItem(layoutKey(active.task));detach();return;}
    active.tree=tree;
    const target=leaves(tree)[0];
    target.ids=[...new Set([...target.ids,...slot.ids.filter(Boolean)])];
    views.get(target)?.renderTabs();position(tree);saveLayout();
  }
  function actions(slot,folder,task){
    return [['새 대화',()=>slot.agent?startChat(folder):showAgent(slot,folder)],['터미널',()=>create(folder,task,slot)]];
  }
  function dragTab(tab,source,item){
    let preview;
    function destination(event){
      for(const [slot,view] of views){
        const r=view.host.getBoundingClientRect();
        const x=(event.clientX-r.left)/r.width,y=(event.clientY-r.top)/r.height;
        if(x<0||x>1||y<0||y>1)continue;
        const header=view.host.querySelector(':scope > header').getBoundingClientRect();
        if(event.clientY>=header.top && event.clientY<header.bottom){
          if(slot===source || (!item && slot.agent))return;
          return {slot,r:header,edge:'center'};
        }
        const nearest=Math.min(x,1-x,y,1-y);
        let edge=nearest===x?'left':nearest===1-x?'right':nearest===y?'top':'bottom';
        if(nearest>.26 || (!slot.agent && !slot.ids.some(Boolean)))edge='center';
        if(edge==='center' && (slot===source || (!item && slot.agent)))return;
        return {slot,r,edge};
      }
    }
    pointerDrag(tab,event=>{
      const target=destination(event);
      if(!target){preview?.remove();preview=null;return;}
      if(!preview){preview=document.createElement('div');preview.className='pty-split-preview';document.body.append(preview);}
      const {r,edge}=target;
      Object.assign(preview.style,{
        left:(r.left+(edge==='right'?r.width/2:0))+'px',top:(r.top+(edge==='bottom'?r.height/2:0))+'px',
        width:(['left','right'].includes(edge)?r.width/2:r.width)+'px',
        height:(['top','bottom'].includes(edge)?r.height/2:r.height)+'px'
      });
    },(event,commit)=>{
      preview?.remove();preview=null;
      if(!commit || !views.has(source))return;
      const drop=destination(event);
      if(!drop)return;
      let target=drop.slot;
      const axis=['left','right'].includes(drop.edge)?'row':'column';
      const before=['left','top'].includes(drop.edge);
      if(target===source && source.ids.filter(Boolean).length+Number(!!source.agent)===1){
        split(source,axis,!before);return;
      }
      if(!item && window.deskUI.reading())return;
      if(drop.edge!=='center')target=split(target,axis,before);
      const id=item?.id??'agent',thread=source.agent;
      if(item)source.ids=source.ids.filter(value=>value!==id);else delete source.agent;
      if(source.selected===id){
        views.get(source).dispose();source.selected=null;
        const next=sessions.find(s=>source.ids.includes(s.id));
        if(next)mount(next,source);
        else if(source.agent)showAgent(source,active.folder);
        else mountEmpty(source);
      }else views.get(source).renderTabs();
      if(item)attach(item,target);
      else{target.agent=thread;showAgent(target,active.folder);}
      if(!source.ids.some(Boolean)&&!source.agent)removePane(source);
      position(active.tree);saveLayout();
    });
  }
  const closing=new Set();
  async function endTerminal(item,project){
    if(remote){
      const address=new URL(await window.workspaceTerminalGateway);
      address.hash=new URLSearchParams({id:item.id,close:'1',resume:'1'});
      const frame=document.createElement('iframe');
      frame.hidden=true;frame.src=address.href;
      const channel=new MessageChannel();
      let timer;
      try{
        await new Promise((resolve,reject)=>{
          timer=setTimeout(()=>reject(Error('터미널 종료 응답을 확인하지 못했어요.')),20000);
          channel.port1.onmessage=e=>{if(e.data==='closed')resolve();};
          frame.onload=()=>frame.contentWindow.postMessage({type:'lecture-terminal-close'},address.origin,[channel.port2]);
          document.body.append(frame);
        });
      }finally{clearTimeout(timer);channel.port1.close();frame.remove();}
      await registry(project,{id:item.id,closed:true});
      localStorage.removeItem(prefix+item.id);
    }else{
      await api('/'+item.id,{type:'close'});
      for(let attempt=0;;attempt++){
        const rows=await api('?project='+encodeURIComponent(project));
        const row=rows.find(entry=>entry.id===item.id);
        if(!row)break;
        if(['ended','offline'].includes(row.state)){await api('/'+item.id,{type:'close'});break;}
        if(attempt>=50)throw Error('터미널이 아직 종료 중이에요.');
        await new Promise(done=>setTimeout(done,120));
      }
      localStorage.removeItem('pty-agent-task:'+item.id);
    }
    localStorage.removeItem('pty-profile:'+item.id);
  }
  function appendTabs(tabs,slot){
    function append(tab,id,item){
      const group=document.createElement('span');group.className='pty-tab-group';
      const label=tab.textContent;
      dragTab(tab,slot,item);
      tab.setAttribute('aria-pressed',String(slot.selected===id));
      const close=button('×',async()=>{
        const key=item?.id??slot.agent;
        if(closing.has(key))return;
        if(item && !confirm(label+' 세션을 종료하고 탭을 닫을까요?'))return;
        const board=active,project=owner();
        closing.add(key);close.disabled=true;
        try{
          if(item)await endTerminal(item,project);
          if(active!==board || !views.has(slot)){await refresh();return;}
          if(item)slot.ids=slot.ids.filter(value=>value!==id);else delete slot.agent;
          const remaining=sessions.filter(row=>row.task===board.task && !row.agentRoot && row.id!==id);
          const hasAgent=leaves(board.tree).some(part=>part.agent);
          const root=sessions.find(row=>row.task===board.task && row.agentRoot);
          if(!remaining.length){
            if(!hasAgent && root)localStorage.removeItem(prefix+root.id);
            if(hasAgent && !root && item){
              const record={...item,project,id:crypto.randomUUID(),agentRoot:true,number:item.number??item.task};
              localStorage.setItem(prefix+record.id,JSON.stringify(record));
            }
          }
          await refresh();
          if(active!==board || !views.has(slot))return;
          if(slot.selected===id){
            const next=remaining.find(row=>slot.ids.includes(row.id));
            if(next)attach(next,slot);
            else if(slot.agent)showAgent(slot,board.folder);
            else removePane(slot);
          }else views.get(slot).renderTabs();
          if(active===board)saveLayout();
        }catch(e){alert(e.message);}finally{closing.delete(key);close.disabled=false;}
      });
      close.className='pty-tab-close';close.title=label+' 탭 닫기';close.setAttribute('aria-label',close.title);
      group.append(tab,close);tabs.append(group);
    }
    for(const item of sessions.filter(row=>slot.ids.includes(row.id))){
      const tab=button(tabName(item),()=>{if(slot.selected!==item.id)attach(item,slot);});
        const icon=document.createElementNS('http://www.w3.org/2000/svg','svg');
        icon.setAttribute('viewBox','0 0 16 16');
        icon.setAttribute('aria-hidden','true');
        icon.innerHTML='<path d="m2.5 3.5 4 4-4 4M8 12h5"/>';
        tab.prepend(icon);
        tab.title=item.cwd;
      append(tab,item.id,item);
    }
    if(slot.agent)append(button(window.botSidebar?.title(slot.agent)||'대화',()=>showAgent(slot,active.folder)),'agent');
  }
  function mountEmpty(slot){
    const host=document.createElement('section');host.className='main-terminal workspace-pty';
    const bar=document.createElement('header');
    const add=button('＋',()=>options(add,actions(slot,active.folder,active.task)));
    add.title='탭 추가';add.setAttribute('aria-label',add.title);
    const tabs=document.createElement('div');tabs.className='pty-tabs';const closeEmpty=button('×',()=>{removePane(slot);});closeEmpty.title='빈 칸 닫기';
    bar.append(tabs,closeEmpty);host.append(bar);active.board.append(host);
    function renderTabs(){
      tabs.replaceChildren();
      appendTabs(tabs,slot);
      closeEmpty.hidden=!!tabs.childElementCount;
      tabs.append(add);
    }
    views.set(slot,{host,renderTabs,dispose(){if(host.contains(wrap)){active.board.before(wrap);wrap.hidden=true;}host.remove();}});
    renderTabs();position(active.tree);
  }
  function showAgent(slot,folder){
    if(views.get(slot)?.host.contains(wrap) && window.deskExtras.current().thread===slot.agent){window.deskUI.focusChatOnOpen();return;}
    if(window.deskUI.reading() && window.deskExtras.current().thread!==slot.agent)throw Error('첨부를 읽은 뒤 대화를 열어 주세요.');
    for(const other of leaves(active.tree)){
      if(other!==slot && other.selected==='agent'){
        views.get(other)?.dispose();other.selected=null;mountEmpty(other);
      }
    }
    views.get(slot)?.dispose();
    slot.agent ||= (folder?'ws-'+folder+'-':'')+crypto.randomUUID();
    slot.selected='agent';mountEmpty(slot);
    if(window.deskExtras.current().thread!==slot.agent)window.deskExtras.newIn('@workspace',folder,slot.agent);
    views.get(slot).host.append(wrap);wrap.hidden=false;saveLayout();
  }
  function storedTree(task){
    try{return JSON.parse(localStorage.getItem(layoutKey(task)));}catch{return null;}
  }
  function primaryThread(root){
    if(root.thread)return root.thread;
    const tree=storedTree(root.task);
    const thread=tree && leaves(tree).find(part=>part.agent)?.agent;
    if(thread){root.thread=thread;localStorage.setItem(prefix+root.id,JSON.stringify(root));}
    return thread;
  }
  function startChat(folder){
    window.deskExtras.newIn('@workspace',folder);
  }
  async function openThread(project,thread){
    if(!project || !thread || owner()!==project)return;
    if(draftThread===thread)return;
    draftThread='';resetMode();
    const matches=()=>active?.project===project && leaves(active.tree).some(part=>part.agent===thread);
    if(matches())return;
    await refresh();
    const current=window.deskExtras.current();
    if(current.project!==project || current.thread!==thread || matches())return;
    const folder=/^ws-([a-f0-9]{16})-/.exec(thread)?.[1]||'';
    const roots=sessions.filter(row=>row.agentRoot);
    let session=roots.find(row=>primaryThread(row)===thread);
    if(!session){
      session=sessions.find(row=>{
        const tree=storedTree(row.task);
        return tree && leaves(tree).some(part=>part.agent===thread);
      });
    }
    if(!session){
      session={project,folder,id:thread,task:thread,thread,agentRoot:true,
        number:1+Math.max(0,...roots.map(row=>row.number||0)),created:Date.now(),cwd:'대화'};
      localStorage.setItem(prefix+thread,JSON.stringify(session));
      localStorage.setItem(layoutKey(thread),JSON.stringify({ids:[],selected:'agent',agent:thread}));
      sessions=[...sessions,session];
    }
    // Select the requested conversation before restoring its sibling terminals.
    const tree=storedTree(session.task);
    const part=tree && leaves(tree).find(part=>part.agent===thread);
    if(tree && !part && session.agentRoot){
      const target=leaves(tree).find(slot=>!slot.agent);
      if(target){target.agent=thread;target.selected='agent';localStorage.setItem(layoutKey(session.task),JSON.stringify(tree));}
    }
    if(part){
      for(const other of leaves(tree))if(other!==part && other.selected==='agent')other.selected=null;
      part.selected='agent';
      localStorage.setItem(layoutKey(session.task),JSON.stringify(tree));
    }
    attach(session);
  }
  function tabName(item){return legacyProfileNames[localStorage.getItem('pty-profile:'+item.id)]||'터미널 '+item.tab;}
  function attach(session,slot){
    if(!active || active.task!==session.task){
      detach();
      const board=document.createElement('div');board.className='workspace-pane-board';wrap.after(board);wrap.hidden=true;
      let tree;
      try{tree=JSON.parse(localStorage.getItem(layoutKey(session.task)));}catch{}
      active={project:owner(),task:session.task,folder:session.folder,board,grips:new Map(),tree:tree||(session.agentRoot?{ids:[],selected:'agent',agent:session.thread||((session.folder?'ws-'+session.folder+'-':'')+crypto.randomUUID())}:leaf(session.id))};
      const slots=leaves(active.tree),known=new Set(slots.flatMap(s=>s.ids));
      for(const item of sessions.filter(s=>s.task===session.task && !s.agentRoot && !known.has(s.id)))slots[0].ids.push(item.id);
      for(const part of slots){
        if(part.selected==='agent' && part.agent){showAgent(part,session.folder);continue;}
        const item=sessions.find(s=>s.id===part.selected)||sessions.find(s=>part.ids.includes(s.id));
        if(item)mount(item,part);else mountEmpty(part);
      }
    }else{
      slot ||= leaves(active.tree).find(part=>part.ids.includes(session.id))||leaves(active.tree)[0];
      if(session.agentRoot){showAgent(slot,session.folder);return;}
      if(!slot.ids.includes(session.id))slot.ids.push(session.id);
      views.get(slot)?.dispose();mount(session,slot);
    }
    position(active.tree);saveLayout();paint();
  }
  function mount(session,slot){
    slot.selected=session.id;
    window.deskHideWorkPanel?.();
    if(drawer.open&&!desk.classList.contains('sidebar-docked'))drawer.close();
    const host=document.createElement('section');host.className='main-terminal workspace-pty';
    const header=document.createElement('header'), tabs=document.createElement('div'), status=document.createElement('small');
    tabs.className='pty-tabs';tabs.setAttribute('aria-label','작업 터미널');
    selectedTabs.set(session.task,session.id);
    const title=tabName(session);
    const surface=document.createElement('div');surface.className='workspace-terminal-screen';
    const add=button('＋',()=>options(add,actions(slot,session.folder,session.task)));
    add.title='탭 추가';add.setAttribute('aria-label',add.title);
    function renderTabs(){
      tabs.replaceChildren();
      appendTabs(tabs,slot);
      tabs.append(add);
      tabs.querySelector('[aria-pressed=true]')?.scrollIntoView({block:'nearest',inline:'nearest'});
    }
    renderTabs();
    header.append(tabs,status);host.append(header,surface);active.board.append(host);
    if(remote){
      const frame=document.createElement('iframe');
      frame.title=title;frame.referrerPolicy='no-referrer';
      frame.allow="clipboard-read 'src'";
      surface.append(frame);
      let disposed=false;
      function updateAppearance(){
        if(gateway)frame.contentWindow?.postMessage({type:'workspace-terminal-appearance',colors:terminalColors(),dark:document.documentElement.dataset.theme==='dark'},new URL(gateway).origin);
      }
      const mobileLayout=matchMedia('(max-width:899px), (pointer:coarse)');
      function updateLayout(){
        if(gateway)frame.contentWindow?.postMessage({type:'lecture-terminal-layout',compact:mobileLayout.matches},new URL(gateway).origin);
      }
      frame.addEventListener('load',()=>{updateAppearance();updateLayout();});
      mobileLayout.addEventListener('change',updateLayout);
      const appearance=new MutationObserver(updateAppearance);
      appearance.observe(document.documentElement,{attributes:true,attributeFilter:['data-theme']});
      window.workspaceTerminalGateway.then(url=>{
        if(disposed)return;
        if(!url){status.textContent='PowerShell 연결을 확인하세요.';return;}
        gateway=url;
        const address=new URL(url);
        address.hash=new URLSearchParams({profile:localStorage.getItem('pty-profile:'+session.id)||'',id:session.id,resume:session.ready?'1':'0',folder:session.rel});
        frame.src=address.href;
      });
      const ready=event=>{
        if(event.source!==frame.contentWindow || !gateway || event.origin!==new URL(gateway).origin || event.data?.type!=='workspace-shell-ready')return;
        session.ready=true;
        registry(session.project,{id:session.id,ready:true}).catch(e=>{status.textContent=e.message});
      };
      window.addEventListener('message',ready);
      views.set(slot,{host,renderTabs,dispose(){disposed=true;mobileLayout.removeEventListener('change',updateLayout);appearance.disconnect();window.removeEventListener('message',ready);host.remove();}});
      paint();
      return;
    }
    const dispose=mountLocalTerminal(session,surface,status);
    views.set(slot,{host,renderTabs,dispose(){dispose();host.remove();}});
    paint();
  }
  function mountLocalTerminal(session,surface,status){
    const xterm=new Terminal({cursorBlink:true,scrollback:5000,fontFamily:'Consolas, monospace',fontSize:14});
    const fit=new FitAddon.FitAddon();xterm.loadAddon(fit);
    function theme(){
      const colors=terminalColors();
      xterm.options.theme={background:colors.canvas,foreground:colors.text,cursor:colors.text,selectionBackground:colors.selected};
      surface.style.backgroundColor=xterm.options.theme.background;
    }
    theme();xterm.open(surface);
    let replaying=true,disposed=false,timer,cursor=0,sending=Promise.resolve();
    function send(body){
      sending=sending.then(()=>api('/'+session.id,body)).catch(e=>{status.textContent=e.message;});
    }
    xterm.onResize(({cols,rows})=>send({type:'resize',cols,rows}));
    xterm.options.disableStdin=true;
    xterm.onData(data=>{if(!replaying)send({type:'input',data});});
    const size=new ResizeObserver(()=>{if(surface.clientWidth&&surface.clientHeight)fit.fit();});
    size.observe(surface);
    const palette=new MutationObserver(theme);palette.observe(document.documentElement,{attributes:true,attributeFilter:['data-theme']});
    function dispose(){disposed=true;clearTimeout(timer);size.disconnect();palette.disconnect();xterm.dispose();}
    if(surface.clientWidth && surface.clientHeight){fit.fit();xterm.focus();}
    async function poll(){
      let delay=200;
      try{
        const r=await api('/'+session.id+'?after='+cursor);
        if(disposed)return;
        if(r.data){await new Promise(done=>xterm.write(r.data,done));cursor=r.cursor;delay=20;}
        if(replaying && (!r.data || !r.more)){replaying=false;xterm.options.disableStdin=false;}
        status.textContent=r.state==='ended'?'종료됨 · 출력 기록':r.state==='offline'?'연결 끊김 · 마지막 출력':'연결됨';
        if(r.state==='ended'&&!r.data){xterm.options.disableStdin=true;return;}
      }catch(e){if(!disposed)status.textContent=e.message;delay=1200;}
      if(!disposed)timer=setTimeout(poll,delay);
    }
    poll();
    return dispose;
  }
  async function panelTerminal(surface,status){
    const {project,thread}=window.deskExtras.current();
    const folder=/^ws-([a-f0-9]{16})-/.exec(thread)?.[1]||'';
    const session=await api('',{project,folder});
    if(!surface.isConnected){await endTerminal(session,project);return;}
    const dispose=mountLocalTerminal(session,surface,status);
    return ()=>{dispose();endTerminal(session,project).catch(error=>alert(error.message));};
  }
  function openCurrent(){
    location.hash='agent';
    const thread=window.deskExtras.current().thread;
    return create(/^ws-([a-f0-9]{16})-/.exec(thread)?.[1]||'');
  }
  window.workspaceTerminals={available:true,panelTerminal:local?panelTerminal:null,menu,create,paint,openCurrent,openThread,async openTask(id){await refresh();const item=sessions.find(s=>String(s.task)===id);if(!item)return false;attach(item);return true;}};
  if(remote)window.addEventListener('storage',e=>{if(e.key?.startsWith(prefix))refresh();});
  drawer.addEventListener('change',e=>{if(e.target.matches('[data-chat],[data-pr],[data-sp]'))detach();},true);
  drawer.addEventListener('threadlist',()=>{if(owner()!==currentProject)refresh().catch(e=>{status.textContent=e.message});else paint();});
  document.addEventListener('visibilitychange',()=>{if(!document.hidden)refresh().catch(e=>{status.textContent=e.message});});
  setInterval(()=>{if(!document.hidden&&drawer.open)refresh().catch(e=>{status.textContent=e.message});},4000);
  refresh().catch(e=>{status.textContent=e.message});
})();
