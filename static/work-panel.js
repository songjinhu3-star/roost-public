(()=>{const open=document.createElement('button');open.id='wp-open';const glyph={space:'M3 4h18v13H3z M9 21h6 M12 17v4',panel:'M3 4h18v16H3z M15 4v16',start:'M12 2a10 10 0 1 0 0 20 10 10 0 0 0 0-20z M15.5 8.5l-2 5-5 2 2-5z',files:'M3 6h7l2 2h9v11H3z M3 10h18',term:'m4 6 6 6-6 6 M13 18h7',web:'M12 2a10 10 0 1 0 .01 0z M2 12h20 M12 2c-5 5-5 15 0 20 5-5 5-15 0-20z',more:'M3 3h6v6H3z M3 14h6v6H3z M14 14h6v6h-6z M17 3v6m-3-3h6'};const ico=k=>`<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${glyph[k]}"/></svg>`;open.innerHTML=ico('panel');open.title='작업 패널';open.setAttribute('aria-label','작업 패널');open.setAttribute('aria-controls','work-panel');open.setAttribute('aria-expanded','false');document.querySelector('.app-topbar').append(open);const p=document.createElement('aside');p.id='work-panel';p.setAttribute('aria-label','작업 패널');p.innerHTML=`<header><button data-home aria-label="시작 화면">${ico('start')} <span>시작</span></button><button data-hide aria-label="작업 패널 닫기">${ico('panel')}</button></header><section data-start aria-label="작업 도구"></section><section data-term hidden><pre role="log" aria-label="터미널 출력"></pre><form><label>/work $</label><input aria-label="터미널 명령" autocomplete="off" spellcheck="false" maxlength="4000"></form></section>`;document.body.append(p);
const grip=document.createElement('div');grip.className='wp-grip';grip.tabIndex=0;grip.setAttribute('role','separator');grip.setAttribute('aria-label','채팅과 작업 패널 비율');grip.setAttribute('aria-controls','work-panel');p.prepend(grip);
const small=matchMedia('(max-width:899px)'),key=()=>small.matches?'wp-height':'wp-width';let share=38,drag=null;
function resize(v){share=Math.max(25,Math.min(65,v));document.body.style.setProperty(small.matches?'--wp-height':'--wp-width',share+(small.matches?'dvh':'vw'));grip.setAttribute('aria-valuenow',Math.round(share));grip.setAttribute('aria-valuetext','작업 패널 '+Math.round(share)+'%')}
function restore(){grip.setAttribute('aria-orientation',small.matches?'horizontal':'vertical');grip.setAttribute('aria-valuemin','25');grip.setAttribute('aria-valuemax','65');const v=Number(localStorage.getItem(key()));resize(v>=25&&v<=65?v:small.matches?48:38)}restore();small.addEventListener('change',restore);
grip.onpointerdown=e=>{if(e.button||!e.isPrimary)return;e.preventDefault();grip.setPointerCapture(e.pointerId);drag={id:e.pointerId,pos:small.matches?e.clientY:e.clientX,start:share};p.classList.add('wp-drag')};grip.onpointermove=e=>{if(drag?.id!==e.pointerId)return;resize(drag.start+(drag.pos-(small.matches?e.clientY:e.clientX))*100/(small.matches?innerHeight:innerWidth))};grip.onlostpointercapture=()=>{if(drag)localStorage.setItem(key(),share);drag=null;p.classList.remove('wp-drag')};grip.onkeydown=e=>{const keys=small.matches?['ArrowUp','ArrowDown']:['ArrowLeft','ArrowRight'];if(keys.includes(e.key)){e.preventDefault();resize(share+(e.key===keys[0]?2:-2));localStorage.setItem(key(),share)}};
const $ = selector => p.querySelector(selector);
const launch = $('[data-start]');
const tabsBar = document.createElement('div');
tabsBar.className = 'wp-tabs-bar';
const tabsList = document.createElement('div');
tabsList.className = 'wp-tabs';
tabsList.setAttribute('role', 'group');
tabsList.setAttribute('aria-label', '열린 도구 탭');
const add = document.createElement('button');
add.type = 'button';
glyph.plus = 'M5 12h14 M12 5v14';
add.innerHTML = ico('plus');
add.setAttribute('aria-label', '새 도구 탭');
add.onclick = () => showView('start');
const startGroup = document.createElement('div');
startGroup.className = 'wp-start-tab';
const startButton = $('[data-home]');
startGroup.append(startButton);
tabsList.append(startGroup);
tabsBar.append(tabsList, add, $('[data-hide]'));
$('header').remove();
p.insertBefore(tabsBar, launch);

const template = $('[data-term]');
template.remove();
const tabs = [];
let selected = null;
let lastTab = null;
let view = 'start';
let powerShellCount = 0;
let browserCount = 0;
let gatewayUrl = '';
const terminalStorage = 'lecture-live-terminal-tabs:v1';
const terminalCatalog = 'lecture-live-terminal-session:v1:';
const terminalIdPattern = /^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$/;
const closingTerminals = new Set();
let restoringTerminals = true;
const viewport = window.visualViewport;
const chat = document.querySelector('#study-desk');

function updateMobileLayout() {
  chat.toggleAttribute('inert', small.matches && document.body.classList.contains('wp-visible'));
  if (!small.matches || !viewport || viewport.scale !== 1) {
    p.style.removeProperty('--wp-viewport-top');
    p.style.removeProperty('--wp-viewport-height');
    return;
  }
  const top = Math.round(viewport.offsetTop) + 'px';
  const height = Math.round(viewport.height) + 'px';
  if (p.style.getPropertyValue('--wp-viewport-top') !== top) p.style.setProperty('--wp-viewport-top', top);
  if (p.style.getPropertyValue('--wp-viewport-height') !== height) p.style.setProperty('--wp-viewport-height', height);
}
viewport?.addEventListener('resize', updateMobileLayout);
viewport?.addEventListener('scroll', updateMobileLayout);

function sendTerminalLayout(frame) {
  frame.contentWindow?.postMessage(
    {type: 'lecture-terminal-layout', compact: small.matches}, new URL(gatewayUrl).origin
  );
}
small.addEventListener('change', () => {
  updateMobileLayout();
  for (const tab of tabs) if (tab.terminalFrame) sendTerminalLayout(tab.terminalFrame);
});
const gatewayReady = location.protocol === 'https:' && location.hostname.endsWith('.ts.net') && !window.chrome?.webview
  ? fetch('/terminal-gateway.local.json', {credentials: 'same-origin', cache: 'no-store'})
    .then(async response => {
      if (!response.ok) return;
      const config = await response.json();
      if (!config?.url || config.appOrigin !== location.origin) return;
      const url = new URL(config.url);
      if (url.protocol !== 'https:' || url.hostname.split('.').slice(1).join('.') !== location.hostname.split('.').slice(1).join('.')) return;
      gatewayUrl = url.href;
    }).catch(() => {})
  : Promise.resolve();

function setVisible(visible) {
  if (visible && small.matches && chat.contains(document.activeElement)) document.activeElement.blur();
  document.body.classList.toggle('wp-visible', visible);
  open.setAttribute('aria-expanded', String(visible));
  updateMobileLayout();
  rememberTerminals();
}
open.onclick = () => setVisible(!document.body.classList.contains('wp-visible'));
$('[data-hide]').onclick = () => { setVisible(false); open.focus(); };
$('[data-home]').onclick = () => showView('start');

function showView(name, tab = null) {
  selected = tab;
  view = name;
  if (tab?.terminalId) mountTerminal(tab);
  if (tab) lastTab = tab;
  window.deskPracticeCode?.(p, tab?.kind === 'code');
  launch.hidden = name !== 'start';

  if (name !== 'tab') startGroup.hidden = false;
  startButton.setAttribute('aria-pressed', String(name !== 'tab'));
  for (const item of tabs) {
    item.section.hidden = item !== selected || item.kind === 'code';
    item.button.setAttribute('aria-pressed', String(item === selected));
  }
  selected?.group.scrollIntoView({block: 'nearest', inline: 'nearest'});
  rememberTerminals();
}

function rememberTerminals() {
  if (!gatewayUrl || restoringTerminals) return;
  const sessions = tabs.filter(tab => tab.terminalId).map(tab => ({id:tab.terminalId, name:tab.name}));
  const active = document.body.classList.contains('wp-visible') ? selected?.terminalId : null;
  try { sessionStorage.setItem(terminalStorage, JSON.stringify({sessions, active})); }
  catch { /* Tabs still reconnect while this page remains open. */ }
}

function storeTerminal(tab, closing = false) {
  try { localStorage.setItem(terminalCatalog + tab.terminalId, JSON.stringify({name:tab.name, closing})); }
  catch { /* The sessionStorage fallback still handles reloads. */ }
}

function readTerminal(key, value) {
  const id = key.slice(terminalCatalog.length);
  try {
    const entry = JSON.parse(value);
    if (terminalIdPattern.test(id) && /^PowerShell \d{1,6}$/.test(entry?.name)) {
      return {id, name:entry.name, closing:entry.closing === true};
    }
  } catch { /* Ignore invalid entries. */ }
  return null;
}

function restoreTerminal(entry) {
  powerShellCount = Math.max(powerShellCount, Number(entry.name.split(' ')[1]));
  if (tabs.some(tab => tab.terminalId === entry.id)) return;
  if (entry.closing) {
    if (closingTerminals.has(entry.id)) return;
    const section = document.createElement('section');
    section.hidden = true;
    p.append(section);
    closeTerminalTab({section, name:entry.name, terminalId:entry.id, resumeTerminal:true});
  } else if (tabs.length < 12) {
    makeTab('term', null, entry);
  }
}

function closeTerminalTab(tab, afterClose) {
  tab.section.hidden = true;
  closingTerminals.add(tab.terminalId);
  mountTerminal(tab, true);
  const frame = tab.terminalFrame;
  const channel = new MessageChannel();
  let sent = false;
  const askToClose = () => {
    if (sent) return;
    sent = true;
    frame.contentWindow?.postMessage({type:'lecture-terminal-close'}, new URL(gatewayUrl).origin, [channel.port2]);
  };
  const timer = setTimeout(remove, 170000);
  function remove() {
    clearTimeout(timer);
    closingTerminals.delete(tab.terminalId);
    channel.port1.close();
    tab.section.remove();
    afterClose?.();
  }
  channel.port1.onmessage = event => {
    if (event.data !== 'closed') return;
    try { localStorage.removeItem(terminalCatalog + tab.terminalId); } catch {}
    remove();
  };
  if (tab.terminalLoaded) askToClose();
  else frame.addEventListener('load', askToClose, {once:true});
}

function closeTab(tab, endSession = true) {
  const index = tabs.indexOf(tab);
  tabs.splice(index, 1);
  tab.dispose?.();
  if (tab.terminalId && endSession) {
    storeTerminal(tab, true);
    closeTerminalTab(tab);
  }
  else tab.section.remove();
  tab.group.remove();
  const neighbor = tabs[index] ?? tabs[index - 1];
  if (lastTab === tab) lastTab = neighbor ?? null;
  if (selected === tab) {
    const next = neighbor && (!neighbor.terminalId || neighbor.terminalFrame) ? neighbor : null;
    showView(next ? 'tab' : 'start', next);
    (next?.button ?? startButton).focus();
  }
  rememberTerminals();
}
let waitingForTerminal = false;
async function openTab(kind, url, fromDesktop = false) {
  if(kind==='term' && !fromDesktop && window.workspaceTerminals?.available) {
    try {await window.workspaceTerminals.openCurrent();}
    catch(error){alert(error.message);}
    return;
  }
  if (kind === 'term') {
    if (waitingForTerminal) return;
    waitingForTerminal = true;
    await gatewayReady;
    waitingForTerminal = false;
  }
  const existing = kind === 'code' && tabs.find(item => item.kind === kind);
  if (existing) {setVisible(true);showView('tab', existing);return;}
  if (tabs.length >= 12) { (selected ?? lastTab)?.button.focus(); return; }
  const tab = makeTab(kind, url);
  setVisible(true);
  showView('tab', tab);
  if (!small.matches && !tab.terminalId) tab.section.querySelector('input')?.focus();
}

function makeTab(kind, url, savedTerminal) {
  const live = kind === 'term' && Boolean(gatewayUrl);
  const localShell = kind === 'term' && !live && window.workspaceTerminals?.panelTerminal;
  const section = kind === 'term' && !live && !localShell ? template.cloneNode(true) : document.createElement('section');
  const toolTitle = {files:'작업 파일',code:'코드 편집기'}[kind];
  const tab = {section, kind, name: savedTerminal?.name ?? toolTitle ?? (kind === 'web' ? '브라우저 ' + (++browserCount)
    : (live ? 'PowerShell ' : '터미널 ') + (++powerShellCount))};
  section.hidden = true;
  const group = document.createElement('div');
  const button = document.createElement('button');
  const close = document.createElement('button');
  button.type = close.type = 'button';
  button.onclick = () => showView('tab', tab);
  close.textContent = '×';
  close.onclick = () => closeTab(tab);
  function setTitle(name) {
    tab.name = button.textContent = name;
    close.setAttribute('aria-label', name + ' 탭 닫기');
  }
  setTitle(tab.name);
  group.append(button, close);
  Object.assign(tab, {group, button});
  if (kind === 'files') {
    mountFiles(section);
  } else if (kind === 'code') {
    // The editor keeps a single model for the current conversation.
  } else if (kind === 'web') {
    tab.webId = crypto.randomUUID();
    tab.browser = window.deskCreateBrowser(section, setTitle, url);
  } else if (live) {
    tab.terminalId = savedTerminal?.id ?? crypto.randomUUID();
    tab.resumeTerminal = Boolean(savedTerminal);
    section.className = 'wp-gateway';
    if (!savedTerminal) storeTerminal(tab);
  } else {
    if (localShell) {
      const surface = document.createElement('div'), status = document.createElement('small');
      surface.className = 'wp-shell-surface';
      section.append(surface,status);
      localShell(surface,status).then(dispose => {tab.dispose = dispose;}).catch(error => {status.textContent=error.message;});
    } else tab.dispose = startScratchShell(section);
  }
  tabs.push(tab);
  tabsList.append(group);
  p.append(section);
  return tab;
}

function mountTerminal(tab, closeOnly = false) {
  if (tab.terminalFrame) return;
  const frame = document.createElement('iframe');
  frame.title = tab.name;
  frame.referrerPolicy = 'no-referrer';
  frame.allow = "clipboard-read 'src'";
  frame.addEventListener('load', () => { tab.terminalLoaded = true; sendTerminalLayout(frame); });
  const address = new URL(gatewayUrl);
  address.hash = new URLSearchParams({
    id:tab.terminalId, resume:tab.resumeTerminal ? '1' : '0', close:closeOnly ? '1' : '0'
  });
  frame.src = address.href;
  tab.terminalFrame = frame;
  tab.section.append(frame);
}
window.workspaceTerminalGateway=gatewayReady.then(()=>gatewayUrl);
window.deskHideWorkPanel=()=>setVisible(false);
let mainTerminal;
window.deskStartTerminal = async () => {
  if (mainTerminal) return;
  const host = document.createElement('section');
  host.className = 'main-terminal';
  host.setAttribute('aria-label','터미널 작업 화면');
  host.innerHTML = '<header><strong>터미널</strong><button type="button">채팅으로 돌아가기</button></header>';
  const wrap = chat.querySelector('.desk-wrap');
  const drawer = chat.querySelector('#workspace-drawer');
  const newChat = chat.querySelector('#desk-new');
  mainTerminal = host;
  wrap.after(host);
  wrap.hidden = true;
  if (document.body.classList.contains('wp-visible')) setVisible(false);
  let dispose, liveTab;
  const close = () => {
    dispose?.();
    host.hidden = true;
    if (liveTab) closeTerminalTab(liveTab, () => host.remove());
    else host.remove();
    mainTerminal = null;
    wrap.hidden = false;
    drawer.removeEventListener('change', onConversation);
    newChat.removeEventListener('click', close);
    window.deskUI.focusChatOnOpen();
  };
  const onConversation = event => { if (event.target.matches('[data-chat],[data-pr],[data-sp]')) close(); };
  drawer.addEventListener('change', onConversation);
  newChat.addEventListener('click', close);
  host.querySelector('button').onclick = close;
  await gatewayReady;
  if (mainTerminal !== host) return;
  if (gatewayUrl) {
    const section = document.createElement('section');
    liveTab = {section, terminalId:crypto.randomUUID(), name:'PowerShell'};
    host.append(section);
    mountTerminal(liveTab);
  } else {
    const section = template.cloneNode(true);
    section.hidden = false;
    host.append(section);
    dispose = startScratchShell(section);
    section.querySelector('input').focus();
  }
};
window.deskWebContext = () => selected?.browser && document.body.classList.contains('wp-visible')
  ? {id:selected.webId,...selected.browser.snapshot()} : null;
window.deskWebAction = event => {
  const action = JSON.parse(event.url);
  const tab = tabs.find(entry => entry.webId === action.id);
  if (tab?.browser) tab.browser.act(action.op,action.url);
};
window.deskOpenWorkTab = openTab;
window.deskShowWorkTools = () => { setVisible(true); showView('start'); };

glyph.code = 'm8 7-5 5 5 5m8-10 5 5-5 5m-3-13-2 16';
function addTools(host, items) {
  const list = document.createElement('div');
  list.className = 'wp-launch';
  for (const [kind, title, description] of items) {
    const button = document.createElement('button');
    button.type = 'button';
    button.dataset.go = kind;
    button.innerHTML = ico(kind) + '<span><strong>' + title + '</strong><small>' + description + '</small></span>';
    button.onclick = () => openTab(kind, undefined, true);
    list.append(button);
  }
  host.append(list);
}
addTools(launch, [
  ['files','작업 파일','이 대화의 파일 보기'], ['term','터미널','터미널 열기'],
  ['web','브라우저','웹페이지 열기'], ['code','코드 편집기','코드 작성 및 편집']
]);
function mountFiles(section) {
  const {project,thread} = window.deskExtras.current();
  section.className = 'wp-files';
  const list = document.createElement('div');
  const note = document.createElement('p');
  note.setAttribute('role','status');
  const older = document.createElement('button');
  older.textContent = '이전 파일 더 보기';
  const refresh = document.createElement('button');
  refresh.textContent = '새로고침';
  section.append(refresh,list,note,older);
  let before;
  async function read(reset) {
    refresh.disabled = older.disabled = true;
    note.textContent = '불러오는 중…';
    try {
      const params = new URLSearchParams({thread,limit:'40'});
      if (!reset && before) params.set('before',before);
      const response = await fetch('/api/study-workspace/projects/'+encodeURIComponent(project)+'/turns?'+params);
      if (!response.ok) throw Error();
      const turns = await response.json();
      if (reset) list.replaceChildren();
      before = turns[0]?.turn_id;
      older.hidden = turns.length < 40;
      function file(name,href) {
        const link = document.createElement('a');
        link.textContent = name;link.href = href;link.download = name;
        list.append(link);
      }
      for (const turn of turns.reverse()) {
        for (const entry of turn.originals || []) {
          file(entry.name,'/api/study-workspace/originals/'+turn.turn_id+'/'+entry.slot+'?'+new URLSearchParams({project,thread}));
        }
        const artifact = /^\[([^\n]+) 다운로드\]\((\/api\/study-workspace\/artifacts\/[a-f0-9]{32})\)/.exec(turn.answer || '');
        if (artifact) file(artifact[1],artifact[2]);
      }
      note.textContent = list.childElementCount ? '' : older.hidden ? '이 대화에 저장된 파일이 없어요.' : '최근 대화에 파일이 없어요.';
    } catch {note.textContent = '파일 목록을 불러오지 못했어요.';}
    finally {refresh.disabled = older.disabled = false;}
  }
  older.hidden = true;
  older.onclick = () => read(false);
  refresh.onclick = () => read(true);
  read(true);
}

function startScratchShell(section) {
  const form = section.querySelector('form');
  const input = form.querySelector('input');
  const output = section.querySelector('pre');
  const prompt = form.querySelector('label');
  let worker = null;
  let timer;
  function log(text) {
    output.textContent = (output.textContent + text + '\n').slice(-80000);
    section.scrollTop = section.scrollHeight;
  }
  function done() {
    clearTimeout(timer);
    input.disabled = false;
    if (!section.hidden && !small.matches) input.focus();
  }
  function dispose() {
    clearTimeout(timer);
    worker?.terminate();
    worker = null;
  }
  function reset(text) {
    dispose();
    log(text);
    prompt.textContent = '/work $';
    done();
  }
  form.onsubmit = event => {
    event.preventDefault();
    const line = input.value;
    if (!line.trim() || input.disabled) return;
    log(prompt.textContent + ' ' + line);
    input.value = '';
    input.disabled = true;
    try {
      worker ??= new Worker('/desk-shell-worker.js', {type: 'module'});
      worker.onmessage = ({data}) => {
        log(data.text + (data.code ? '\n종료 코드: ' + data.code : ''));
        prompt.textContent = data.cwd + ' $';
        done();
      };
      worker.onerror = () => reset('셸을 시작하지 못해 초기화했어요.');
      timer = setTimeout(() => reset('실행 시간이 초과되어 임시 셸을 초기화했어요.'), 10000);
      worker.postMessage(line);
    } catch { reset('이 브라우저에서 셸을 시작하지 못했어요.'); }
  };
  return dispose;
}
showView('start');
gatewayReady.then(() => {
  try {
    if (!gatewayUrl) return;
    const saved = JSON.parse(sessionStorage.getItem(terminalStorage) || '{}');
    const entries = new Map();
    try {
      for (const key of Object.keys(localStorage)) {
        if (!key.startsWith(terminalCatalog)) continue;
        const entry = readTerminal(key, localStorage.getItem(key));
        if (entry) entries.set(entry.id, entry);
      }
    } catch {}
    for (const item of Array.isArray(saved.sessions) ? saved.sessions : []) {
      if (!terminalIdPattern.test(item?.id) || !/^PowerShell \d{1,6}$/.test(item.name) || entries.has(item.id)) continue;
      entries.set(item.id, item);
      storeTerminal({terminalId:item.id, name:item.name});
    }
    [...entries.values()].sort((a,b) => a.name.localeCompare(b.name, undefined, {numeric:true})).forEach(restoreTerminal);
    const previous = tabs.find(tab => tab.terminalId && tab.terminalId === saved.active);
    if (previous && location.hash === '#agent') {
      showView('tab', previous);
      setVisible(true);
    }
  } catch { /* Missing or invalid browser storage leaves a fresh panel. */ }
  finally { restoringTerminals = false; }
});
window.addEventListener('storage', event => {
  if (!gatewayUrl || event.storageArea !== localStorage || !event.key?.startsWith(terminalCatalog)) return;
  const entry = readTerminal(event.key, event.newValue);
  const tab = tabs.find(item => terminalCatalog + item.terminalId === event.key);
  if (tab && (!entry || entry.closing)) closeTab(tab, false);
  else if (!tab && entry && !entry.closing) restoreTerminal(entry);
});
})();
