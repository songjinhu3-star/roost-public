(() => {
  const panel = document.querySelector('#space-agent');
  const desktop = document.querySelector('#space-desktop');
  const toggle = document.querySelector('.app-rail .sa-toggle');
  const form = panel.querySelector('form');
  const input = form.querySelector('textarea');
  const send = form.querySelector('[type=submit]');
  const model = form.querySelector('[data-model]');
  const effort = form.querySelector('[data-effort]');
  const files = form.querySelector('[type=file]');
  const fileList = form.querySelector('.sa-files');
  function showFiles() {
    fileList.hidden = !files.files.length;
    fileList.querySelector('span').textContent = Array.from(files.files,f=>f.name).join(', ');
  }
  files.onchange = showFiles;
  fileList.querySelector('button').onclick = () => { files.value = ''; showFiles(); };
  let refreshLabels, pickedEffort = '';
  function updateModels() {
    const controls = window.deskExtras;
    if (!controls) return;
    refreshLabels ??= controls.composerLabels(model,effort);
    const previous = model.value;
    controls.copyModelOptions(model);
    model.value = previous;
    controls.configureEffort(effort,model.value);
    if (Array.from(effort.options).some(o=>o.value === pickedEffort)) effort.value = pickedEffort;
    refreshLabels();
  }
  window.addEventListener('desk-model-options',updateModels);
  document.addEventListener('DOMContentLoaded',updateModels);
  model.onchange = () => {
    pickedEffort = '';
    window.deskExtras.configureEffort(effort,model.value);
    refreshLabels();
  };
  effort.onchange = () => { pickedEffort = effort.value; };
  const log = panel.querySelector('.sa-log');
  const status = panel.querySelector('[role=status]');
  const roost = '/api/study-workspace';
  const thread = '스페이스 관리';
  const projectUrl = roost + '/projects/default/';
  const query = '?thread=' + encodeURIComponent(thread);
  function currentApp() {
    if (['#agent', '#bots', '#split'].includes(location.hash)) return null;
    if (location.hash === '#space') return '스페이스';
    return document.querySelector('.app-rail [data-space-app][aria-current="page"]')?.getAttribute('aria-label');
  }
  const key = 'roost.space-agent.open';
  let open = localStorage.getItem(key);
  open = open === null ? innerWidth >= 800 : open === 'true';
  let timer, generation = 0, pending, followup, sending = false;

  const grip = panel.querySelector('.sa-grip');
  let preferredWidth = 280;
  const wide = matchMedia('(min-width:800px)');
  let drag = null;
  function widthKey() {
    return 'roost.space-agent.width.' + (wide.matches ? 'desktop' : 'mobile');
  }
  function applyWidth(value) {
    const available = document.documentElement.clientWidth - toggle.closest('nav').offsetWidth;
    const max = Math.max(1, Math.min(560, available - (wide.matches ? 200 : 18)));
    const min = Math.min(220,max);
    preferredWidth = Math.max(min,Math.min(280,max - 48));
    const width = Math.round(Math.max(min, Math.min(max,value ?? preferredWidth)));
    document.body.style.setProperty('--space-agent-width',width+'px');
    grip.setAttribute('aria-valuemin',min);
    grip.setAttribute('aria-valuemax',max);
    grip.setAttribute('aria-valuenow',width);
    return width;
  }
  function restoreWidth() {
    const saved = Number(localStorage.getItem(widthKey()));
    applyWidth(Number.isFinite(saved) && saved > 0 ? saved : undefined);
  }
  grip.onpointerdown = e => {
    if (!e.isPrimary || e.button !== 0) return;
    e.preventDefault();
    drag = {id:e.pointerId, widthAt:window.sidebarWidthAtPointer(e.clientX,panel.offsetWidth,preferredWidth)};
    grip.setPointerCapture(e.pointerId);
  };
  grip.onpointermove = e => {
    if (drag?.id === e.pointerId) applyWidth(drag.widthAt(e.clientX));
  };
  grip.onpointerup = e => {
    if (drag?.id !== e.pointerId) return;
    localStorage.setItem(widthKey(),applyWidth(drag.widthAt(e.clientX)));
    drag = null;
  };
  grip.onlostpointercapture = grip.onpointercancel = () => {
    if (drag) { drag = null; restoreWidth(); }
  };
  grip.onkeydown = e => {
    const widths = {ArrowLeft:panel.offsetWidth-8, ArrowRight:panel.offsetWidth+8,
      Home:Number(grip.getAttribute('aria-valuemin')), End:Number(grip.getAttribute('aria-valuemax'))};
    if (!Object.hasOwn(widths,e.key)) return;
    e.preventDefault();
    localStorage.setItem(widthKey(),applyWidth(widths[e.key]));
  };
  window.addEventListener('resize',() => { if (!drag) restoreWidth(); });
  restoreWidth();

  async function api(url, body) {
    const response = await fetch(url, body === undefined ? {cache:'no-store'} : {
      method:'POST', headers:{'Content-Type':'application/json','X-Notes-Client':'local'},
      body:JSON.stringify(body)
    });
    if (!response.ok) {
      const detail = await response.json().catch(() => ({}));
      throw Error(typeof detail.detail === 'string' ? detail.detail : '요청을 처리하지 못했어요.');
    }
    return response.json();
  }

  function paint(turns, current) {
    const messages = turns.flatMap(t => [['user',t.question],['assistant',t.answer]]);
    if (current) messages.push(['user',current.question]);
    const signature = JSON.stringify(messages);
    if (log.dataset.messages === signature) return;
    const atEnd = log.scrollHeight - log.scrollTop - log.clientHeight < 40;
    log.replaceChildren(...messages.map(([role,text]) => {
      const p = document.createElement('p');
      p.className = 'sa-' + role;
      p.textContent = text;
      return p;
    }));
    log.dataset.messages = signature;
    if (atEnd) log.scrollTop = log.scrollHeight;
  }

  async function sync() {
    clearTimeout(timer);
    const id = ++generation;
    if (!open || !currentApp() || sending) return;
    send.disabled = true;
    try {
      const rows = await api(projectUrl + 'workflow' + query);
      const active = rows.find(r => ['queued','running','waiting'].includes(r.state));
      const turns = await api(projectUrl + 'turns' + query + '&limit=40');
      if (generation !== id) return;
      pending = active;
      followup = active?.state === 'waiting' && active.pending_question;
      files.disabled = model.disabled = !!followup;
      if (followup) effort.disabled = true; else effort.disabled = effort.hidden;
      paint(turns, active && !turns.some(t => t.turn_id === active.turn_id) ? active : null);
      status.textContent = followup || active?.stage || (active ? '응답 대기 중…' : rows[0]?.error || '');
      send.disabled = !!active && !followup;
      if (active) timer = setTimeout(sync,1400);
    } catch (e) {
      if (generation !== id) return;
      status.textContent = e.message;
      timer = setTimeout(sync,4000);
    }
  }

  function render() {
    const available = !!currentApp();
    document.body.classList.toggle('has-app-agent',available);
    panel.classList.toggle('sa-open',available && open);
    toggle.setAttribute('aria-expanded',String(available && open));
    toggle.setAttribute('aria-label',open ? '에이전트 접기' : '에이전트 열기');
    sync();
  }
  function setOpen(value) {
    open = value;
    localStorage.setItem(key,String(value));
    render();
  }
  toggle.onclick = () => setOpen(!open);
  form.onsubmit = async e => {
    e.preventDefault();
    const question = input.value.trim();
    if (!question || sending || send.disabled) return;
    sending = send.disabled = true;
    ++generation;
    clearTimeout(timer);
    status.textContent = '보내는 중…';
    try {
      if (followup && pending) {
        await api(roost + '/runs/' + pending.id + '/reply',{seq:pending.seq,answer:question});
      } else {
        const apps = [...desktop.querySelectorAll('.space-app')].map(a =>
          desktop.hidden ? a.textContent.trim() : a.textContent.trim() + ' (' + a.offsetLeft + ', ' + a.offsetTop + ')');
        const context = '현재 Roost 화면: ' + currentApp() + '\n스페이스 앱: ' + apps.join(', ');
        if (files.files.length > 11) throw Error('스페이스 정보와 함께 파일을 11개까지 보낼 수 있어요.');
        const attachments = await window.deskExtras.encodeFiles([
          ...files.files,new File([context],'space-context.txt',{type:'text/plain'})
        ]);
        await api(roost + '/runs/' + crypto.randomUUID(),{project:'default',thread,question,
          model:model.value, effort:effort.value, files:attachments, use_materials:false});
      }
      input.value = '';
      input.style.height = '';
      if (!followup) { files.value = ''; showFiles(); }
      sending = false;
      sync();
    } catch (err) {
      sending = send.disabled = false;
      status.textContent = err.message;
    }
  };
  input.oninput = () => {
    input.style.height = 'auto';
    input.style.height = Math.min(input.scrollHeight,140) + 'px';
  };
  input.onkeydown = e => {
    if (window.deskBasics?.enter(e)) {
      e.preventDefault();
      form.requestSubmit();
    }
  };
  window.addEventListener('hashchange',render);
  render();
})();
