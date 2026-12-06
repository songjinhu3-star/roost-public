if(new URLSearchParams(location.hash.slice(1)).get('compose')==='1'){
  // Keep the user's submit gesture and shell input on the terminal origin.
  const form=document.createElement('form'), input=document.createElement('textarea');
  const submit=document.createElement('button');
  input.placeholder='명령을 입력하거나 비워 두고 시작하세요';input.setAttribute('aria-label','터미널 명령');input.maxLength=3000;
  submit.type='submit';submit.textContent='↑';submit.setAttribute('aria-label','명령 보내기');
  form.className='command-compose';form.append(input,submit);document.body.replaceChildren(form);
  let origin='',submitted='';
  window.addEventListener('message',event=>{
    if(event.source!==parent || !URL.canParse(event.origin) || new URL(event.origin).hostname!==location.hostname || !event.origin.startsWith('https://'))return;
    if(event.data?.type==='draft-retry' && submitted){
      sessionStorage.removeItem('submitted-command:'+submitted);submitted='';submit.disabled=false;
    }
    const initial=event.data?.type==='draft-init' && !origin;
    if(!initial && !(origin===event.origin && event.data?.type==='draft-theme'))return;
    if(initial){
      origin=event.origin;input.value=String(event.data.text||'').slice(0,3000);
    }
    for(const key of ['background','textColor','hintColor','sendBackground','sendText']){
      if(CSS.supports('color',event.data[key]))form.style.setProperty('--'+key,event.data[key]);
    }
    document.documentElement.style.colorScheme=event.data.dark?'dark':'light';
    if(initial)parent.postMessage({type:'draft-ready'},origin);
  });
  input.oninput=()=>{if(origin)parent.postMessage({type:'draft-change',text:input.value},origin);};
  input.onkeydown=event=>{
    if(event.key==='Enter' && !event.shiftKey && !event.isComposing && event.keyCode!==229){
      event.preventDefault();form.requestSubmit();
    }
  };
  form.onsubmit=event=>{
    event.preventDefault();
    if(!origin || submitted)return;
    submitted=crypto.randomUUID();
    sessionStorage.setItem('submitted-command:'+submitted,JSON.stringify({time:Date.now(),text:input.value}));
    submit.disabled=true;parent.postMessage({type:'draft-submit',id:submitted},origin);
  };
}else{
const coarsePointer = window.matchMedia?.('(any-pointer: coarse)')?.matches === true;
const terminal = new Terminal({
  cursorBlink: true, screenReaderMode: !coarsePointer, scrollback: 5000, fontSize: 14,
  fontFamily: 'Consolas, "Malgun Gothic", monospace',
  theme: {background: '#ffffff', foreground: '#18201d', cursor: '#18201d', selectionBackground: '#cfe1f4'}
});
const fit = new FitAddon.FitAddon();
terminal.loadAddon(fit);
const container = document.querySelector('#terminal');
terminal.open(container);
const statusText = document.querySelector('#status');
const retry = document.querySelector('#retry');
const touchKeys = document.querySelector('.touch-keys');
const modifierButtons = [...touchKeys.querySelectorAll('[data-mod]')];
const pasteDialog = document.querySelector('#paste-dialog');
const pasteText = pasteDialog.querySelector('textarea');
const modifiers = new Set();
const arrowCodes = {ArrowUp: 'A', ArrowDown: 'B', ArrowRight: 'C', ArrowLeft: 'D'};
window.addEventListener('message', event => {
  if (event.source !== parent) return;
  if (URL.canParse(event.origin) && new URL(event.origin).hostname === location.hostname
      && event.origin.startsWith('https://')) {
    if(event.data?.type==='workspace-terminal-appearance'){
      const colors=event.data.colors;
      if(!colors || !['canvas','text','panel','muted','line','selected'].every(key=>/^#[0-9a-f]{6}$/i.test(colors[key])))return;
      for(const key of ['canvas','text','panel','muted','line','selected'])document.documentElement.style.setProperty('--term-'+key,colors[key]);
      document.documentElement.style.colorScheme=event.data.dark?'dark':'light';
      terminal.options.theme={background:colors.canvas,foreground:colors.text,cursor:colors.text,selectionBackground:colors.selected};
    }
    if (event.data?.type === 'lecture-terminal-layout') document.body.classList.toggle('compact', event.data.compact === true);
    if (event.data?.type === 'lecture-terminal-close') closeSession(event.ports[0]);
  }
});
let socket;
function send(message) {
  if (connected && socket?.readyState === WebSocket.OPEN) socket.send(JSON.stringify(message));
}
let fitTimer = 0;
let touching = false;
let pendingResize = false;
let lastFitWidth = 0;
let lastFitHeight = 0;
function resize() {
  clearTimeout(fitTimer);
  fitTimer = 0;
  const width = container.clientWidth;
  const height = container.clientHeight;
  if (!width || !height) return;
  lastFitWidth = width;
  lastFitHeight = height;
  pendingResize = false;
  fit.fit();
}
function scheduleResize() {
  const width = container.clientWidth;
  const height = container.clientHeight;
  if (!width || !height) return;
  if (width === lastFitWidth && Math.abs(height - lastFitHeight) < 4) return;
  if (touching) {
    pendingResize = true;
    return;
  }
  clearTimeout(fitTimer);
  fitTimer = setTimeout(resize, 120);
}
new ResizeObserver(scheduleResize).observe(container);
terminal.onResize(({cols, rows}) => send({type: 'resize', cols, rows}));

let touchState = null;
let touchRaf = 0;
let inertiaFrame = 0;
let currentSubRow = 0;
function setSubRowOffset(px) {
  const rowsEl = container.querySelector('.xterm-rows');
  if (!rowsEl) {
    currentSubRow = 0;
    return;
  }
  if (!px || Math.abs(px) < 0.25) {
    currentSubRow = 0;
    if (rowsEl.style.transform) rowsEl.style.transform = '';
  } else {
    currentSubRow = px;
    rowsEl.style.transform = `translate3d(0, ${(-px).toFixed(2)}px, 0)`;
  }
}
function canUseSubRow() {
  const mouseMode = terminal.modes?.mouseTrackingMode && terminal.modes.mouseTrackingMode !== 'none';
  const active = terminal.buffer?.active;
  return !mouseMode && active?.type === 'normal' && active.baseY > 0;
}
function stopAnimations() {
  let wasMoving = false;
  if (touchRaf) {
    cancelAnimationFrame(touchRaf);
    touchRaf = 0;
  }
  if (inertiaFrame) {
    cancelAnimationFrame(inertiaFrame);
    inertiaFrame = 0;
    wasMoving = true;
  }
  return wasMoving;
}
function getRowHeight() {
  const screen = container.querySelector('.xterm-screen');
  return (screen?.clientHeight && terminal.rows) ? screen.clientHeight / terminal.rows : 18;
}
function scrollByPixels(deltaPx, clientX, clientY, remainder) {
  let total = remainder + deltaPx;
  const rowHeight = getRowHeight();
  const mouseMode = terminal.modes?.mouseTrackingMode && terminal.modes.mouseTrackingMode !== 'none';
  const active = terminal.buffer?.active;
  const altBuffer = active?.type === 'alternate' && active.baseY === 0;
  const lines = Math.trunc(total / rowHeight);
  if (lines) {
    total -= lines * rowHeight;
    if (mouseMode || altBuffer) {
      const dir = lines > 0 ? 1 : -1;
      const steps = Math.min(8, Math.abs(lines));
      for (let i = 0; i < steps; i++) {
        terminal.element?.dispatchEvent(new WheelEvent('wheel', {
          deltaY: dir,
          deltaMode: WheelEvent.DOM_DELTA_LINE,
          clientX,
          clientY,
          bubbles: true,
          cancelable: true
        }));
      }
    } else {
      terminal.scrollLines(lines);
    }
  }
  if (mouseMode || altBuffer) {
    // The program receives full wheel steps. Preview the fractional drag locally.
    setSubRowOffset(total);
  } else if (active?.type === 'normal') {
    if ((total < 0 && active.viewportY <= 0) || (total > 0 && active.viewportY >= active.baseY)) {
      total = 0;
    }
    setSubRowOffset(active.baseY > 0 ? total : 0);
  } else {
    setSubRowOffset(0);
  }
  return total;
}
function settleSubRow(remainder) {
  if (canUseSubRow()) {
    const rowHeight = getRowHeight();
    if (Math.abs(remainder) >= rowHeight * 0.5) {
      terminal.scrollLines(remainder > 0 ? 1 : -1);
    }
  }
  setSubRowOffset(0);
}
terminal.onScroll(() => {
  if (!touching && !inertiaFrame) setSubRowOffset(0);
});
container.addEventListener('touchstart', event => {
  event.stopPropagation();
  const wasFlinging = stopAnimations();
  if (event.touches.length !== 1) {
    touchState = null;
    touching = false;
    setSubRowOffset(0);
    return;
  }
  touching = true;
  const touch = event.touches[0];
  const now = performance.now();
  touchState = {
    id: touch.identifier,
    startX: touch.clientX,
    startY: touch.clientY,
    lastY: touch.clientY,
    startTime: now,
    lastMoveTime: now,
    velTime: now,
    velDy: 0,
    samples: 0,
    velocity: 0,
    pendingDy: 0,
    remainder: currentSubRow,
    moved: false,
    dragging: false,
    wasFlinging
  };
}, {capture: true, passive: true});
container.addEventListener('touchmove', event => {
  event.stopPropagation();
  if (event.cancelable) event.preventDefault();
  if (!touchState || event.touches.length !== 1) return;
  const touch = event.touches[0];
  if (touch.identifier !== touchState.id) return;
  touchState.moved = true;
  const totalDx = touchState.startX - touch.clientX;
  const totalDy = touchState.startY - touch.clientY;
  if (!touchState.dragging) {
    if (Math.hypot(totalDx, totalDy) < 5) return;
    touchState.dragging = true;
    touchState.lastY = touch.clientY;
    touchState.velTime = performance.now();
    touchState.velDy = 0;
    return;
  }
  const now = performance.now();
  const dy = touchState.lastY - touch.clientY;
  touchState.pendingDy += dy;
  touchState.velDy += dy;
  const dt = now - touchState.velTime;
  if (dt >= 4) {
    const instantV = touchState.velDy / dt;
    touchState.velocity = touchState.samples++ ? (touchState.velocity * 0.35 + instantV * 0.65) : instantV;
    touchState.velDy = 0;
    touchState.velTime = now;
  }
  touchState.lastY = touch.clientY;
  touchState.lastMoveTime = now;
  if (!touchRaf) {
    touchRaf = requestAnimationFrame(() => {
      touchRaf = 0;
      if (!touchState || !touchState.pendingDy) return;
      const delta = touchState.pendingDy;
      touchState.pendingDy = 0;
      touchState.remainder = scrollByPixels(delta, touchState.startX, touchState.startY, touchState.remainder);
    });
  }
}, {capture: true, passive: false});
function endTouch(event) {
  event.stopPropagation();
  if (!touchState) return;
  const state = touchState;
  if (touchRaf) {
    cancelAnimationFrame(touchRaf);
    touchRaf = 0;
  }
  if (state.pendingDy) {
    state.remainder = scrollByPixels(state.pendingDy, state.startX, state.startY, state.remainder);
    state.pendingDy = 0;
  }
  if (event.touches.length === 0) {
    touchState = null;
    touching = false;
    if (pendingResize) scheduleResize();
  }
  const now = performance.now();
  if (!state.dragging) {
    settleSubRow(state.remainder);
    if (state.wasFlinging) {
      if (event.cancelable) event.preventDefault();
    } else if (event.type === 'touchend' && state.moved && now - state.startTime < 300) {
      terminal.focus();
    }
    return;
  }
  const tailDt = now - state.velTime;
  if (state.velDy && tailDt > 0 && tailDt < 50) {
    const instantV = state.velDy / tailDt;
    state.velocity = state.samples ? (state.velocity * 0.35 + instantV * 0.65) : instantV;
  }
  if (event.type === 'touchcancel' || now - state.lastMoveTime >= 90 || Math.abs(state.velocity) <= 0.12) {
    settleSubRow(state.remainder);
    return;
  }
  let velocity = Math.max(-8, Math.min(8, state.velocity));
  let prevTime = now;
  let remainder = state.remainder;
  const {startX, startY} = state;
  function step(frameTime) {
    const dt = Math.min(32, Math.max(1, frameTime - prevTime));
    prevTime = frameTime;
    velocity *= Math.pow(0.968, dt / 16.67);
    if (Math.abs(velocity) < 0.03) {
      inertiaFrame = 0;
      settleSubRow(remainder);
      return;
    }
    remainder = scrollByPixels(velocity * dt, startX, startY, remainder);
    const active = terminal.buffer?.active;
    const mouseMode = terminal.modes?.mouseTrackingMode && terminal.modes.mouseTrackingMode !== 'none';
    if (!mouseMode && active?.type === 'normal') {
      if ((velocity < 0 && active.viewportY <= 0) || (velocity > 0 && active.viewportY >= active.baseY)) {
        inertiaFrame = 0;
        setSubRowOffset(0);
        return;
      }
    }
    inertiaFrame = requestAnimationFrame(step);
  }
  inertiaFrame = requestAnimationFrame(step);
}
container.addEventListener('touchend', endTouch, {capture: true, passive: false});
container.addEventListener('touchcancel', endTouch, {capture: true, passive: true});
function clearModifiers() {
  modifiers.clear();
  for (const button of modifierButtons) button.setAttribute('aria-pressed', 'false');
}

function sendInput(data) {
  send({type: 'input', data});
}

terminal.onData(data => {
  if (modifiers.size) {
    if (data.length === 1 && !/\p{C}/u.test(data)) {
      // Mobile IMEs often deliver text without a keydown event.
      if (modifiers.has('shift')) data = data.toUpperCase();
      if (modifiers.has('ctrl') && /^[a-z@\[\\\]^_ ]$/i.test(data)) {
        data = String.fromCharCode(data.toUpperCase().charCodeAt(0) & 31);
      }
      if (modifiers.has('alt')) data = '\x1b' + data;
    }
    clearModifiers();
  }
  sendInput(data);
});
terminal.attachCustomKeyEventHandler(event =>
  !(event.ctrlKey && !event.altKey && event.key.toLowerCase() === 'v'));

function tapKey(key) {
  const alt = modifiers.has('alt');
  const shift = modifiers.has('shift');
  const ctrl = modifiers.has('ctrl');
  const arrow = arrowCodes[key];
  let data;
  if (arrow) {
    const code = 1 + Number(shift) + 2 * Number(alt) + 4 * Number(ctrl);
    data = code > 1 ? `\x1b[1;${code}${arrow}`
      : (terminal.modes.applicationCursorKeysMode ? '\x1bO' : '\x1b[') + arrow;
  } else {
    data = {Escape: '\x1b', Tab: shift ? '\x1b[Z' : '\t', Enter: '\r'}[key];
    if (alt) data = '\x1b' + data;
  }
  clearModifiers();
  sendInput(data);
}

// Keep the soft keyboard in its current state while tapping a shortcut.
touchKeys.addEventListener('pointerdown', event => event.preventDefault());
touchKeys.addEventListener('click', event => {
  const button = event.target.closest('button');
  if (!button) return;
  const {key, mod} = button.dataset;
  if (key) tapKey(key);
  if (mod) {
    if (modifiers.has(mod)) modifiers.delete(mod);
    else modifiers.add(mod);
    button.setAttribute('aria-pressed', String(modifiers.has(mod)));
  }
});
document.querySelector('#keyboard').onclick = () => {
  if (document.activeElement === terminal.textarea) terminal.blur();
  else terminal.focus();
};
document.querySelector('#paste').onclick = async () => {
  clearModifiers();
  try {
    const text = await navigator.clipboard.readText();
    if (text) terminal.paste(text);
  } catch {
    pasteDialog.returnValue = '';
    pasteText.value = '';
    pasteDialog.showModal();
  }
};
pasteDialog.addEventListener('close', () => {
  if (pasteDialog.returnValue === 'paste' && pasteText.value) terminal.paste(pasteText.value);
  pasteText.value = '';
});

function setConnected(connected) {
  for (const button of touchKeys.querySelectorAll('button')) button.disabled = !connected;
  if (!connected) clearModifiers();
}

const params = new URLSearchParams(location.hash.slice(1));
const closeOnly = params.get('close') === '1';
const sessionId = params.get('id') || crypto.randomUUID();
let established = params.get('resume') === '1';
let profileStarted=established;
let initialFolder = !established && params.has('folder') ? params.get('folder') : null;
let offset = 0;
let tries = 0;
let retryTimer;
let timeoutTimer;
let retryNew = false;
let stopping = false;
let ended = false;
let connected = false;
let lastResponse = 0;

function terminalState(text, allowNew = false) {
  statusText.textContent = text;
  retry.hidden = false;
  retry.textContent = allowNew ? '새 세션' : '다시 연결';
  retryNew = allowNew;
}

function reconnect() {
  clearTimeout(retryTimer);
  const delay = Math.min(15000, 750 * 2 ** Math.min(tries++, 5));
  retryTimer = setTimeout(connect, delay);
}

function connect(reset = false) {
  if (closeOnly || stopping || (ended && !reset)) return;
  clearTimeout(retryTimer);
  clearTimeout(timeoutTimer);
  setConnected(false);
  connected = false;
  retry.hidden = true;
  statusText.textContent = established ? '다시 연결 중…' : '연결 중…';
  if (reset) {
    established = false;
    ended = false;
    offset = 0;
    terminal.reset();
  }

  const previous = socket;
  const address = new URL('/session', location.href);
  address.protocol = 'wss:';
  address.search = new URLSearchParams({id:sessionId, offset, create:established ? '0' : '1', reset:reset ? '1' : '0'});
  const connection = socket = new WebSocket(address);
  previous?.close();
  connection.binaryType = 'arraybuffer';
  timeoutTimer = setTimeout(() => connection.close(), 12000);
  connection.onmessage = event => {
    if (connection !== socket || stopping) return;
    lastResponse = Date.now();
    if (typeof event.data !== 'string') {
      terminal.write(new Uint8Array(event.data));
      offset += event.data.byteLength;
      return;
    }
    const message = JSON.parse(event.data);
    if (message.state === 'ready' || message.state === 'history') {
      connected = false;
      setConnected(false);
      if (offset !== message.offset) {
        terminal.reset();
        if (message.offset) terminal.writeln('이전 출력 일부를 생략했습니다.');
        offset = message.offset;
      }
      if (message.state === 'history') return;
      tries = 0;
      established = true;
      return;
    }
    if (message.state === 'synced') {
      // Replayed output can make xterm generate terminal replies. Keep stdin
      // disconnected until all replay bytes have actually been parsed.
      terminal.write('', () => {
        if (connection !== socket || connection.readyState !== WebSocket.OPEN || stopping || ended) return;
        clearTimeout(timeoutTimer);
        connected = true;
        setConnected(true);
        retry.hidden = true;
        statusText.textContent = '연결됨';
        if(initialFolder!==null){
          const rel=initialFolder;
          initialFolder=null;
          if(rel.length<=800 && !/[\\:\x00-\x1f]/.test(rel) && !rel.startsWith('/') && !rel.split('/').some(part=>part==='..'||part==='.')){
            const path='C:\\BotWork'+(rel?'\\'+rel:'');
            const encoded=btoa(String.fromCharCode(...new TextEncoder().encode(path)));
            send({type:'input',data:"Set-Location -LiteralPath ([Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('"+encoded+"')))\r"});
          }
        }
        if(!profileStarted && ['codex','claude','opencode','pi'].includes(params.get('profile'))){
          profileStarted=true;send({type:'input',data:params.get('profile')+'\r'});
        }
        const key='submitted-command:'+sessionId;
        const raw=sessionStorage.getItem(key);
        if(raw){
          sessionStorage.removeItem(key);
          const command=JSON.parse(raw);
          if(command.text.trim() && Date.now()-command.time<120000)send({type:'input',data:command.text.replace(/\r?\n/g,'\r')+'\r'});
        }
        if(params.has('folder'))parent.postMessage({type:'workspace-shell-ready'},'*');
        resize();
        send({type:'resize', cols:terminal.cols, rows:terminal.rows});
      });
      return;
    }
    if (message.state === 'expired' || message.state === 'ended') {
      ended = true;
      connected = false;
      setConnected(false);
      terminalState(message.state === 'expired' ? '이전 PowerShell 세션을 찾을 수 없습니다.' : 'PowerShell 세션이 종료됐습니다.', true);
    } else if (message.state === 'limit') {
      ended = true;
      terminalState('열린 터미널 수가 한도에 도달했습니다.', true);
    }
  };
  connection.onclose = event => {
    if (connection !== socket || stopping) return;
    connected = false;
    clearTimeout(timeoutTimer);
    setConnected(false);
    if (ended) return;
    if (event.code === 4000 || event.code === 4001) {
      ended = true;
      terminalState(event.code === 4000 ? 'PowerShell 세션이 종료됐습니다.' : '다른 화면에서 이 세션에 연결했습니다.', event.code === 4000);
      return;
    }
    terminalState('연결 끊김 · 세션 유지 중');
    reconnect();
  };
}

async function closeSession(port) {
  if (stopping) return;
  stopping = true;
  connected = false;
  clearTimeout(retryTimer);
  setConnected(false);
  const closeUrl = '/session/' + encodeURIComponent(sessionId) + '/close';
  for (let attempt = 0; attempt < 12; attempt++) {
    try {
      const response = await fetch(closeUrl, {method:'POST', keepalive:true, signal:AbortSignal.timeout(8000)});
      if (response.ok) {
        port?.postMessage('closed');
        return;
      }
    } catch { /* Retry so a brief network loss cannot prevent an explicit close. */ }
    await new Promise(resolve => setTimeout(resolve, 5000));
  }
  socket?.close();
}

function recoverIfNeeded() {
  if (stopping || ended) return;
  if (socket?.readyState === WebSocket.CLOSED || (connected && Date.now() - lastResponse > 20000)) connect();
  else if (connected) send({type:'ping'});
}
window.addEventListener('online', () => { if (!ended && !stopping) connect(); });
document.addEventListener('visibilitychange', () => { if (!document.hidden) recoverIfNeeded(); });
setInterval(recoverIfNeeded, 10000);
retry.onclick = () => retryNew ? connect(true) : connect();
connect();

}
