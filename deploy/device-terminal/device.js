const $ = id => document.getElementById(id);
const coarsePointer = window.matchMedia?.('(any-pointer: coarse)')?.matches === true;
const term = new Terminal({cursorBlink:true,screenReaderMode:!coarsePointer,scrollback:5000,fontSize:14,
  fontFamily:'Consolas, "Malgun Gothic", monospace',theme:{background:'#ffffff',foreground:'#17251e',cursor:'#17251e'}});
const fit = new FitAddon.FitAddon();
term.loadAddon(fit);
let opened = false, pins;
window.showStatus = text => { $('status').textContent = text; };
window.deviceClientReady = () => { $('connect').disabled = false; showStatus(''); initBrowserIdentity().catch(() => showStatus('기기 키를 준비하지 못했어요.')); };
window.writeTerminal = data => term.write(data);
window.sessionOpened = () => {
  $('enroll').hidden = true; $('signin').hidden = true; $('status').hidden = true; $('disconnect').hidden = false;
  $('terminal').hidden = false;
  if (!opened) { term.open($('terminal')); opened = true; }
  fit.fit(); resizeDeviceSession(term.cols,term.rows); term.focus();
};
window.sessionClosed = text => {
  $('enroll').hidden = false; $('usekey').disabled = false; $('signin').hidden = false; $('status').hidden = false; $('disconnect').hidden = true;
  $('terminal').hidden = true; $('connect').disabled = false;
  term.reset();
  showStatus(text.includes('unable to authenticate') ? 'Windows에서 이 키로 로그인할 수 없어요. 설정한 Windows 계정에 등록된 기기 키인지 확인해 주세요.' : text);
};
let fitTimer = 0;
new ResizeObserver(() => {
  if (!opened || $('terminal').hidden) return;
  clearTimeout(fitTimer);
  fitTimer = setTimeout(() => { if (opened && !$('terminal').hidden) fit.fit(); }, 120);
}).observe($('terminal'));
(() => {
  const el = $('terminal');
  let state = null;
  let frame = 0;
  const setOffset = offset => {
    const rows = el.querySelector('.xterm-rows');
    if (rows) rows.style.transform = offset ? `translate3d(0, ${-offset}px, 0)` : '';
  };
  const clear = () => {
    if (frame) cancelAnimationFrame(frame);
    frame = 0;
    state = null;
    setOffset(0);
  };
  const scroll = () => {
    const screen = el.querySelector('.xterm-screen');
    const rowHeight = (screen?.clientHeight && term.rows) ? screen.clientHeight / term.rows : 18;
    const distance = state.remainder + state.pending;
    const lines = Math.trunc(distance / rowHeight);
    state.remainder = distance - lines * rowHeight;
    state.pending = 0;
    const mouseMode = term.modes?.mouseTrackingMode && term.modes.mouseTrackingMode !== 'none';
    const active = term.buffer.active;
    if (mouseMode || active.type === 'alternate') {
      const direction = Math.sign(lines);
      for (let i = 0; i < Math.min(8, Math.abs(lines)); i++) {
        term.element?.dispatchEvent(new WheelEvent('wheel', {
          deltaY: direction, deltaMode: WheelEvent.DOM_DELTA_LINE,
          clientX: state.startX, clientY: state.startY, bubbles: true, cancelable: true
        }));
      }
    } else {
      if (lines) term.scrollLines(lines);
      if ((state.remainder < 0 && active.viewportY <= 0) ||
          (state.remainder > 0 && active.viewportY >= active.baseY)) state.remainder = 0;
    }
    setOffset(state.remainder);
  };
  el.addEventListener('touchstart', e => {
    e.stopPropagation();
    clear();
    if (e.touches.length !== 1) return;
    const t = e.touches[0];
    state = {id: t.identifier, startX: t.clientX, startY: t.clientY, lastY: t.clientY, remainder: 0, pending: 0, dragging: false};
  }, {capture: true, passive: true});
  el.addEventListener('touchmove', e => {
    e.stopPropagation();
    if (e.cancelable) e.preventDefault();
    if (!state || e.touches.length !== 1 || e.touches[0].identifier !== state.id) return;
    const t = e.touches[0];
    if (!state.dragging) {
      if (Math.hypot(state.startX - t.clientX, state.startY - t.clientY) < 5) return;
      state.dragging = true;
    }
    state.pending += state.lastY - t.clientY;
    state.lastY = t.clientY;
    if (!frame) frame = requestAnimationFrame(() => {
      frame = 0;
      if (state?.pending) scroll();
    });
  }, {capture: true, passive: false});
  el.addEventListener('touchend', e => {
    e.stopPropagation();
    if (state?.pending) scroll();
    clear();
  }, {capture: true, passive: true});
  el.addEventListener('touchcancel', e => {
    e.stopPropagation();
    clear();
  }, {capture: true, passive: true});
})();
term.onData(text => window.sendDeviceInput?.(text));
term.onResize(({cols,rows})=>window.resizeDeviceSession?.(cols,rows));
$('disconnect').onclick = () => window.disconnectDevice?.();
window.addEventListener('pagehide',() => window.disconnectDevice?.());
$('signin').onsubmit = async event => {
  event.preventDefault();
  const file = $('key').files[0];
  if (!file || file.size>131072) { showStatus('128 KB 이하의 SSH 개인 키 파일을 선택해 주세요.'); return; }
  $('connect').disabled = true;
  try {
    const bytes = new Uint8Array(await file.arrayBuffer());
    try { openDeviceSession(bytes,$('passphrase').value,pins,80,24); }
    finally { bytes.fill(0); $('passphrase').value=''; $('key').value=''; }
  } catch { sessionClosed('키를 읽지 못했어요. 다시 선택해 주세요.'); }
};
(async()=>{
  const config = await (await fetch('./config.json', {cache:'no-store'})).json();
  if (typeof config.sshUser !== 'string' || !config.sshUser.trim() || config.sshUser.length > 128 || config.sshUser === 'YOUR_WINDOWS_USER') throw Error('Configure sshUser');
  window.deviceTerminalConfig = Object.freeze({sshUser:config.sshUser});
  $('ssh-user').textContent = config.sshUser;
  pins=await (await fetch('./host-pins.json',{cache:'no-store'})).json();
  if (!Array.isArray(pins)||!pins.length) throw Error();
  const go = new Go();
  const {instance} = await WebAssembly.instantiateStreaming(fetch('./client.wasm'),go.importObject);
  await go.run(instance);
})().catch(()=>showStatus('SSH 클라이언트를 시작할 수 없어요. 페이지를 다시 열어 주세요.'));
