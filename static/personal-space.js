(() => {
  'use strict';
  const dialog=document.querySelector('#personal-library'), viewer=document.querySelector('#personal-viewer');
  const area=dialog.querySelector('section'), status=dialog.querySelector('[role=status]');
  let revision=0, opened=null;
  async function api(path,method='GET',body) {
    const r=await fetch('/api/'+path,{method,cache:'no-store',headers:{'Content-Type':'application/json','X-Notes-Client':'local'},body:body===undefined?undefined:JSON.stringify(body)});
    const result=await r.json();
    if (!r.ok) throw Error(result.detail || '요청을 완료하지 못했어요.');
    return result;
  }
  function el(tag,text) {
    const e=document.createElement(tag);
    if(text!==undefined)e.textContent=text;
    return e;
  }
  function action(btn,fn) {
    btn.onclick=async ev=>{
      if(ev.defaultPrevented)return;
      btn.disabled=true;
      try { await fn(); }
      catch(e){ status.textContent=e.message; if(!dialog.open)alert(e.message); }
      finally {btn.disabled=false;}
    };
    return btn;
  }
  function button(label,fn){return action(el('button',label),fn);}
  function terminal(){
    if(dialog.open)dialog.close();
    location.hash='agent';
    if(window.chrome?.webview && !window.workspaceTerminals?.available)window.chrome.webview.postMessage('terminal:');
    else window.deskOpenWorkTab('term');
  }
  const startMode=el('select');
  startMode.className='desk-start-mode';
  startMode.setAttribute('aria-label','새 대화 시작 방식');
  startMode.add(new Option('채팅','chat'));
  if(['127.0.0.1','localhost'].includes(location.hostname) || (location.protocol==='https:' && location.hostname.endsWith('.ts.net')))startMode.add(new Option('터미널','terminal'));
  const launchPicker=el('label');
  launchPicker.className='desk-launch-picker';
  launchPicker.append(el('span','실행 유형'),startMode);
  document.querySelector('.desk-compose').before(launchPicker);
  async function launch(item) {
    if(item.kind==='bot'){
      if(window.deskUI.reading())throw Error('첨부를 읽은 뒤 봇을 여세요.');
      await window.botSidebar.enter(item);
      return;
    }
    if(item.kind==='web'){
      location.hash='agent'; await window.deskOpenWorkTab('web',item.url);return;
    }
    const link=viewer.querySelector('a');
    link.hidden=item.kind!=='web';
    if(item.url)link.href=item.url;else link.removeAttribute('href');
    viewer.querySelector('strong').textContent=item.name;
    const frame=el('iframe');frame.title=item.name;frame.referrerPolicy='no-referrer';
    frame.sandbox=item.kind==='html'?'allow-scripts':'allow-scripts allow-forms';
    if(item.kind==='html'){
      const token=Array.from(crypto.getRandomValues(new Uint32Array(4)),n=>n.toString(16).padStart(8,'0')).join('');
      opened={frame,id:item.id,token};
      frame.src='/api/personal/apps/'+item.id+'/html#'+token;
    }else frame.src=item.url;
    viewer.append(frame);viewer.showModal();
  }
  window.addEventListener('message',async e=>{
    const app=opened, port=e.ports[0],msg=e.data;
    if(!app||!port||e.source!==app.frame.contentWindow||e.origin!=='null'||msg?.spaceToken!==app.token)return;
    try{
      const path='personal/apps/'+app.id+'/data';
      if(msg.op==='load')port.postMessage(await api(path));
      else if(msg.op==='save'){await api(path,'POST',{value:msg.value});port.postMessage({value:true});}
    }catch(err){port.postMessage({error:err.message});}
    finally{port.close();}
  });
  viewer.onclose=()=>{opened=null;viewer.querySelector('iframe')?.remove();};
  document.querySelectorAll('[data-close-personal]').forEach(b=>b.onclick=()=>b.closest('dialog').close());
  async function spaceApps(){return (await api('personal/apps')).filter(item=>item.kind==='html'||item.kind==='web')}
  window.personalBots={
    open:launch,
    update:(id,name,guide,members)=>api('personal/apps/'+id+'/profile','POST',{name,guide,members}),
    async list(){return (await api('personal/apps')).filter(item=>item.kind==='bot');},
    async create(name,guide,members){
      const result=await api('personal/apps','POST',{kind:'bot',name,value:guide,members});
      return {id:result.id,kind:'bot',name};
    }
  };
  function line(text,control){
    const row=el('div');row.className='personal-item';row.append(typeof text==='string'?el('span',text):text,control);return row;
  }
  async function view(name){
    if(name==='terminal'){terminal();return;}
    const id=++revision;
    area.replaceChildren();status.textContent='';
  dialog.querySelectorAll('[data-view]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.view===name)));
    if(name==='memory'){
      const memo=await api('study-workspace/memory');if(id!==revision)return;
      const label=el('label','대화에서 참고할 개인 메모리'),input=el('textarea');input.rows=9;input.maxLength=8000;input.value=memo.body;label.append(input);
      area.append(label,button('메모리 저장',async()=>{await api('study-workspace/memory','POST',{body:input.value});status.textContent='저장했어요.';}));return;
    }
    const items=await spaceApps();if(id!==revision)return;
    const form=el('form');
    form.innerHTML='<label>종류<select name="kind"><option value="html">직접 만든 HTML 앱</option><option value="web">외부 웹앱</option></select></label><label data-title>이름<input name="title" required maxlength="60"></label><label data-file>단일 HTML 파일 (2 MB까지)<input type="file" accept=".html,.htm" name="file"></label><label data-url>HTTPS 주소<input type="url" name="url"></label><button>앱 목록에 추가</button>';
    const fields=form.elements;
    function sync(){
      const kind=fields.kind.value;
      for(const [type,field] of [['html','file'],['web','url']]){
        const on=kind===type;
        form.querySelector('[data-'+field+']').hidden=!on;
        fields[field].disabled=!on;fields[field].required=on;
      }

    }
    fields.kind.onchange=sync;sync();
    form.onsubmit=async e=>{
      e.preventDefault();
      const submit=form.querySelector('button');if(submit.disabled)return;submit.disabled=true;
      try{
        const kind=fields.kind.value;
        if(kind==='html'&&fields.file.files[0].size>2000000)throw Error('2 MB 이하의 HTML 파일을 선택하세요.');
        const value=kind==='html'?await fields.file.files[0].text():fields.url.value;
        await api('personal/apps','POST',{kind,name:fields.title.value,value});
        await view('apps');status.textContent='앱 목록에 추가했어요.';
      }catch(err){status.textContent=err.message;}finally{submit.disabled=false;}
    };
    area.append(form);
    const guide=el('details');guide.append(el('summary','HTML 앱 데이터 저장 방법'),
      el('code','await spaceData.save({ count: 1 }); const data = await spaceData.load();'));
    area.append(guide);
    for(const item of items)area.append(line(button(item.name,async()=>{dialog.close();await launch(item);}),button('제거',async()=>{
      if(!confirm(item.name+(item.kind==='html'?' 앱과 이 앱이 저장한 데이터를 삭제할까요?':'을 앱 목록에서 제거할까요?')))return;
      await api('personal/apps/'+item.id,'DELETE');await view('apps');
    })));
  }
  dialog.querySelectorAll('[data-view]').forEach(b=>action(b,()=>view(b.dataset.view)));
  dialog.addEventListener('close',()=>{revision++;});
})();
