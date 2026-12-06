(() => {
  'use strict';
  const prefix='desk-sidebar-item:';
  const key=(project,kind,id)=>prefix+JSON.stringify([project,kind,id]);
  function meta(project,kind,id){
    try{return JSON.parse(localStorage.getItem(key(project,kind,id)))||{};}catch{return {};}
  }
  function save(project,kind,id,patch){
    localStorage.setItem(key(project,kind,id),JSON.stringify({...meta(project,kind,id),...patch}));
  }
  function read(project,kind,id){save(project,kind,id,{unread:false,seen:kind==='thread'?window.deskExtras.latestTurn(id):null});}
  function unread(project,kind,id){
    const state=meta(project,kind,id);
    return state.unread===true || (kind==='thread' && state.seen!=null && window.deskExtras.latestTurn(id)>state.seen);
  }
  function decorate(row,project,kind,id){
    const state=meta(project,kind,id);
    row.classList.add('sidebar-action-row');
    row.dataset.sectionName=state.section||'';
    row.classList.toggle('sidebar-unread',unread(project,kind,id));
    row.dataset.itemPinned=String(!!state.pinned);
  }
  function group(container){
    const parents=new Set([...container.querySelectorAll('.sidebar-action-row')].map(r=>r.parentElement));
    for(const parent of parents){
      const rows=[...parent.children].filter(r=>r.classList.contains('sidebar-action-row'));
      const sorted=[...rows].sort((a,b)=>(a.dataset.sectionName||'').localeCompare(b.dataset.sectionName||'','ko') ||
        Number(b.dataset.itemPinned==='true')-Number(a.dataset.itemPinned==='true'));
      const reordered=sorted.some((row,i)=>row!==rows[i]);
      let previous='';
      sorted.forEach(row=>{
        const name=row.dataset.sectionName;
        if(name && name!==previous)row.dataset.sectionHeading=name;else delete row.dataset.sectionHeading;
        previous=name;
        if(reordered)parent.append(row);
      });
    }
  }
  let popup;
  function close(){popup?.remove();popup=null;}
  function show(anchor,event,item){
    close();
    const {project,kind,id,title,refresh}=item;
    const url=new URL('/',location.origin);
    url.searchParams.set('deskProject',project);
    url.searchParams.set(kind==='task'?'deskTask':'deskThread',id);
    url.hash='agent';
    const menu=document.createElement('div');popup=menu;
    menu.className='sidebar-item-menu';menu.setAttribute('popover','auto');
    menu.setAttribute('role','menu');menu.setAttribute('aria-label','항목 옵션');
    const drawer=document.querySelector('#workspace-drawer');
    drawer.append(menu);menu.addEventListener('toggle',()=>{if(!menu.matches(':popover-open')&&popup===menu)close();});
    const box=anchor.getBoundingClientRect(),x=event?.clientX||box.left,y=event?.clientY||box.bottom;
    function place(){
      const r=menu.getBoundingClientRect();
      menu.style.left=Math.max(4,Math.min(x,innerWidth-r.width-4))+'px';
      menu.style.top=Math.max(4,Math.min(y,innerHeight-r.height-4))+'px';
      menu.querySelector('button')?.focus();
    }
    function option(label,action,sub=false){
      const button=document.createElement('button');button.type='button';button.textContent=label;
      button.setAttribute('role','menuitem');
      if(sub){button.setAttribute('aria-haspopup','menu');button.className='has-submenu';}
      button.onclick=async()=>{
        if(!sub)close();
        try{await action();}catch(e){if(e.name!=='AbortError')alert(e.message);}
      };
      menu.append(button);
    }
    function section(value){save(project,kind,id,{section:value});refresh();}
    function sections(){
      menu.replaceChildren();
      option('섹션 없음',()=>section(''));
      const names=new Set();
      for(const k of Object.keys(localStorage).filter(k=>k.startsWith(prefix))){
        const [owner]=JSON.parse(k.slice(prefix.length));
        const name=JSON.parse(localStorage[k]).section;
        if(owner===project&&name)names.add(name);
      }
      for(const name of [...names].sort())option(name,()=>section(name));
      option('새 섹션…',()=>{const name=prompt('새 섹션 이름')?.trim();if(name)section(name);});
      place();
    }
    async function copy(value){await navigator.clipboard.writeText(value);}
    async function conversation(){
      const r=await fetch('/api/study-workspace/projects/'+encodeURIComponent(project)+'/turns?thread='+encodeURIComponent(id));
      if(!r.ok)throw Error('대화를 불러올 수 없어요.');
      const turns=(await r.json()).filter(t=>t.thread===id);
      return [title,...turns.flatMap(t=>['나\n'+t.question,'에이전트\n'+(t.answer||'')])].join('\n\n');
    }
    option('이름 변경',()=>{const value=prompt('이름 변경',title)?.trim();if(value&&value!==title)return item.rename(value);});
    option(item.pinned?'고정 해제':'고정',()=>item.pin(!item.pinned));
    const isUnread=unread(project,kind,id);
    option(isUnread?'읽음으로 표시':'읽지 않음으로 표시',()=>{
      if(isUnread)read(project,kind,id);else save(project,kind,id,{unread:true});
      refresh();
    });
    option('섹션',sections,true);
    option('공유',async()=>{
      const data=kind==='thread'?{title,url:url.href}:{title,text:title+'\n'+(anchor.title||'')};
      if(navigator.share)await navigator.share(data);else{await copy(data.url||data.text);alert('공유할 내용을 복사했어요.');}
    });
    option('복사',()=>{
      menu.replaceChildren();option('이름 복사',()=>copy(title));option('링크 복사',()=>copy(url.href));
      if(kind==='thread')option('대화 내용 복사',async()=>copy(await conversation()));
      else option('작업 폴더 경로 복사',()=>copy(anchor.title));
      place();
    },true);
    option('새 창에서 열기',()=>window.open(url.href,'_blank','noopener,popup'));
    option(item.archived?'보관 해제':'보관',item.archive);
    if(item.remove)option('삭제',()=>{if(confirm('이 대화와 메시지를 삭제할까요?'))return item.remove();});
    menu.onkeydown=e=>{
      const buttons=[...menu.querySelectorAll('button')],index=buttons.indexOf(document.activeElement);
      if(['ArrowUp','ArrowDown'].includes(e.key)){e.preventDefault();buttons[(index+(e.key==='ArrowDown'?1:-1)+buttons.length)%buttons.length].focus();}
      if(e.key==='Escape'){e.preventDefault();close();anchor.focus();}
    };
    menu.showPopover();place();
  }
  function formatRow(button,end){
    button.classList.add('workspace-item-button');
    const title=document.createElement('span');title.className='ws-chat-title';
    while(button.firstChild)title.append(button.firstChild);
    button.append(title);
    if(!Number.isFinite(end))return;
    const time=document.createElement('time'),date=new Date(end*1000);
    time.dateTime=date.toISOString();time.title=date.toLocaleString('ko-KR');
    const minutes=Math.max(0,Math.floor((Date.now()/1000-end)/60));
    time.textContent=minutes<1?'지금':minutes<60?minutes+'min':minutes<1440?Math.floor(minutes/60)+'h':Math.floor(minutes/1440)+'d';
    button.append(time);
  }
  window.sidebarActions={formatRow,show,close,get open(){return !!popup;},meta,save,read,decorate,group};
  const params=new URLSearchParams(location.search);
  const project=params.get('deskProject'),task=params.get('deskTask'),thread=params.get('deskThread');
  if(!project||(!task&&!thread))return;
  document.addEventListener('DOMContentLoaded',async()=>{
    try{
      const desk=window.deskExtras;
      for(let i=0;i<100&&!document.querySelector('#workspace-drawer [data-pr]')?.options.length;i++)await new Promise(r=>setTimeout(r,100));
      await desk.selectProject(project);
      if(task){
        if(!await window.workspaceTerminals?.openTask(task))throw Error('이 브라우저에서 해당 작업을 찾을 수 없어요.');
      }else{
        if(!desk.threads().some(([id])=>id===thread))throw Error('대화를 찾을 수 없어요. 프로젝트와 보관함을 확인하세요.');
        desk.newIn(desk.courseOf(thread),'',thread);
      }
    }catch(e){alert(e.message);}
  });
})();
