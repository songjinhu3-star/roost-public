// Use the whole section and its adjacent gap as a drop target on both input paths.
function rosterDrop(list, source, x, y) {
  const bounds = list.getBoundingClientRect();
  if (x < bounds.left || x > bounds.right || y < bounds.top || y > bounds.bottom) return null;
  const hit = list.ownerDocument.elementFromPoint(x, y);
  if (!hit || !list.contains(hit) || hit.closest('.bs-chief, input')) return null;
  const groups = [...list.querySelectorAll('details.bs-section')];
  let group = hit.closest('details.bs-section');
  if (!group) {
    if (!groups.length || y < groups[0].getBoundingClientRect().top - 12) return null;
    group = groups.find(g => y <= g.getBoundingClientRect().bottom) || groups.at(-1);
  }
  const header = group.querySelector('summary');
  const section = header.dataset.botSection;
  if (source.matches('summary')) {
    if (header === source) return null;
    const rect = group.getBoundingClientRect();
    const after = y >= rect.top + rect.height / 2;
    return {node: group, mark: after ? 'after' : 'before',
      action: {type:'sectionReorder', source:source.dataset.botSection, target:section, after}};
  }
  const row = hit.closest('[data-manual-order-id]');
  if (row === source) return null;
  const target = row?.dataset.manualOrderId;
  const action = {type:'move', source:source.dataset.manualOrderId, section};
  if (!row || target === 'chief') return {node:header, mark:'section', action};
  const rect = row.getBoundingClientRect();
  action.target = target;
  action.after = y >= rect.top + rect.height / 2;
  return {node:row, mark:action.after ? 'after' : 'before', action};
}
// Mobile owns touch input early so native long-press cannot steal/cancel a held drag.
// Touch-only ordering: hold still keeps the existing context menu; hold + move drags.
function installBotTouchOrder(list, getActions, env = globalThis) {
  const doc = list.ownerDocument;
  const win = doc.defaultView;
  const now = () => env.performance.now();
  const HOLD = 450, DISTANCE = 10;
  let gesture = null, frame = 0, momentumFrame = 0, suppressUntil = 0, explicitTap = false;
  const stopMomentum = () => { win.cancelAnimationFrame(momentumFrame); momentumFrame = 0; };
  const momentum = (velocity) => {
    stopMomentum();
    let speed = Math.max(-2.5, Math.min(2.5, velocity)), at = now();
    const step = () => {
      const time = now(), dt = Math.min(32, Math.max(1, time - at)); at = time;
      const before = list.scrollTop;
      list.scrollTop += speed * dt;
      speed *= Math.pow(.92, dt / 16);
      if (Math.abs(speed) > .02 && Math.abs(list.scrollTop - before) > .1 && list.isConnected) momentumFrame = win.requestAnimationFrame(step);
      else momentumFrame = 0;
    };
    if (Math.abs(speed) > .02) momentumFrame = win.requestAnimationFrame(step);
  };
  const clearMarks = () => {
    for (const node of list.querySelectorAll('[data-order-drop]')) node.removeAttribute('data-order-drop');
  };
  const sourceAt = (target) => {
    if (!(target instanceof win.Element)) return null;
    if (target.closest('input,textarea,select,[contenteditable=true],.bt-section-mobile-menu')) return null;
    const row = target.closest('[data-manual-order-id]');
    if (row && list.contains(row)) return { node: row, kind: 'bot', id: row.dataset.manualOrderId };
    const section = target.closest('.bt-section-header[data-bot-section]');
    return section && list.contains(section) ? { node: section, kind: 'section', id: section.dataset.botSection } : null;
  };
  const pointFrom = (touches, id) => [...touches].find((touch) => touch.identifier === id);
  const dropAt = (x, y) => {
    const g = gesture;
    if (!g?.dragging || !g.node.isConnected) return null;
    return rosterDrop(list, g.node, x, y);
  };
  const paint = () => {
    const g = gesture;
    if (!g?.dragging) return;
    g.ghost.style.transform = `translate3d(${Math.max(0, Math.min(win.innerWidth - g.width, g.x - g.offsetX))}px,${g.y - g.offsetY}px,0)`;
    clearMarks();
    const target = dropAt(g.x, g.y);
    if (target) target.node.dataset.orderDrop = target.mark;
  };
  const tick = () => {
    const g = gesture;
    if (!g?.dragging) return;
    if (!g.node.isConnected) { finish(false); return; }
    const bounds = list.getBoundingClientRect();
    const top = Math.max(0, bounds.top), bottom = Math.min(win.innerHeight, bounds.bottom);
    if (g.x >= bounds.left && g.x <= bounds.right && g.y >= top && g.y <= bottom) {
      if (g.y < top + 40) list.scrollTop -= Math.max(2, Math.ceil((top + 40 - g.y) / 3));
      else if (g.y > bottom - 40) list.scrollTop += Math.max(2, Math.ceil((g.y - bottom + 40) / 3));
    }
    paint();
    frame = win.requestAnimationFrame(tick);
  };
  const finish = (commit) => {
    const g = gesture;
    if (!g) return;
    const target = commit && g.dragging ? dropAt(g.x, g.y) : null;
    gesture = null;
    win.clearTimeout(g.holdTimer);
    g.node.removeAttribute('data-touch-order-pressed');
    g.node.draggable = g.wasDraggable;
    win.cancelAnimationFrame(frame); frame = 0;
    g.ghost?.remove();
    g.node.removeAttribute('data-touch-order-moving');
    if (g.dragging) { suppressUntil = now() + 700; clearMarks(); doc.body.removeAttribute('data-bt-touch-order'); }
    if (target) getActions().dispatch(target.action);
  };
  const startDrag = () => {
    const g = gesture;
    const rect = g.node.getBoundingClientRect();
    win.clearTimeout(g.holdTimer);
    g.dragging = true;
    g.width = rect.width;
    g.offsetX = g.startX - rect.left;
    g.offsetY = g.startY - rect.top;
    g.ghost = g.node.cloneNode(true);
    g.ghost.classList.add('bt-touch-order-ghost');
    g.ghost.removeAttribute('id');
    for (const child of g.ghost.querySelectorAll('[id]')) child.removeAttribute('id');
    for (const attribute of ['data-manual-order-id','data-bot-id','data-room-id','data-agent-id','data-bot-section','draggable','data-touch-order-pressed']) g.ghost.removeAttribute(attribute);
    g.ghost.setAttribute('aria-hidden', 'true');
    g.ghost.inert = true;
    g.ghost.style.width = `${rect.width}px`;
    g.node.dataset.touchOrderMoving = 'true';
    doc.body.dataset.btTouchOrder = 'true';
    getActions().closeMenu?.();
    win.dispatchEvent(new win.Event('ds-bot-touch-order-start'));
    list.appendChild(g.ghost);
    win.getSelection()?.removeAllRanges();
    paint();
    frame = win.requestAnimationFrame(tick);
  };
  const openHeldMenu = (g) => {
    if (gesture !== g || g.dragging || g.scrolling || !g.node.isConnected) return;
    g.armed = true;
    g.openingMenu = true;
    // Reuse the existing row/header React context-menu handler, not a new options UI.
    try { g.node.dispatchEvent(new win.MouseEvent('contextmenu', { bubbles:true, cancelable:true, clientX:g.startX, clientY:g.startY, button:2 })); }
    finally { g.openingMenu = false; }
  };
  const start = (event) => {
    stopMomentum();
    if (event.touches.length !== 1 || gesture) { finish(false); return; }
    const source = sourceAt(event.target);
    if (!source || !event.cancelable) return;
    // Own this touch sequence before Android can start a native drag/callout and cancel it.
    // Quick swipes are scrolled below; taps and the original menu are preserved explicitly.
    event.preventDefault();
    const touch = event.touches[0], at = now();
    const g = gesture = { ...source, identifier: touch.identifier, at, startX: touch.clientX, startY: touch.clientY, x: touch.clientX, y: touch.clientY, lastY:touch.clientY, lastAt:at, velocity:0, dragging:false, scrolling:false, armed:false, wasDraggable:source.node.draggable };
    source.node.dataset.touchOrderPressed = 'true';
    source.node.draggable = false;
    g.holdTimer = win.setTimeout(() => openHeldMenu(g), HOLD);
  };
  const move = (event) => {
    if (!gesture) return;
    if (event.touches.length !== 1) { finish(false); return; }
    const g = gesture, touch = pointFrom(event.touches, g.identifier);
    if (!touch) { finish(false); return; }
    if (event.cancelable) event.preventDefault();
    const at = now(), dy = g.lastY - touch.clientY, dt = Math.max(1, at - g.lastAt);
    g.x = touch.clientX; g.y = touch.clientY;
    if (!g.dragging && !g.scrolling && Math.hypot(g.x - g.startX, g.y - g.startY) >= DISTANCE) {
      if ((g.armed || at - g.at >= HOLD) && g.wasDraggable) startDrag();
      else { g.scrolling = true; win.clearTimeout(g.holdTimer); }
    }
    if (g.scrolling) {
      list.scrollTop += dy;
      g.velocity = g.velocity * .3 + Math.max(-3, Math.min(3, dy / dt)) * .7;
    }
    g.lastY = g.y; g.lastAt = at;
    if (g.dragging) paint();
  };
  const end = (event) => {
    const g = gesture;
    if (!g) return;
    const touch = pointFrom(event.changedTouches, g.identifier);
    if (!touch) return;
    if (event.cancelable) event.preventDefault();
    g.x = touch.clientX; g.y = touch.clientY;
    const tapped = !g.dragging && !g.scrolling && !g.armed && now() - g.at < HOLD;
    // A short quiet gap before release stops old velocity from producing a late fling.
    const velocity = g.scrolling && now() - g.lastAt < 80 ? g.velocity : 0;
    if (!g.dragging && !g.scrolling && !g.armed && now() - g.at >= HOLD) openHeldMenu(g);
    finish(g.dragging);
    if (velocity) momentum(velocity);
    if (tapped && g.node.isConnected) {
      explicitTap = true;
      try { g.node.click(); } finally { explicitTap = false; }
    }
  };
  const cancel = () => { stopMomentum(); finish(false); };
  const multiStart = (event) => {
    if (list.contains(event.target)) stopMomentum();
    if (event.touches.length > 1) cancel();
  };
  const context = (event) => {
    if (gesture && (gesture.node === event.target || gesture.node.contains(event.target))) {
      if (gesture.openingMenu) return;
      // Only our deliberate long-hold event opens the menu during a touch sequence.
      event.preventDefault(); event.stopImmediatePropagation(); return;
    }
    if (gesture?.dragging || now() < suppressUntil && list.contains(event.target)) { event.preventDefault(); event.stopImmediatePropagation(); }
  };
  const click = (event) => {
    if (!explicitTap && (gesture || now() < suppressUntil) && list.contains(event.target)) { event.preventDefault(); event.stopImmediatePropagation(); }
  };
  const nativeDrag = (event) => {
    // Some Android browsers emit HTML dragstart during a touch hold.
    // Keep the touch gesture under this controller, leave mouse dragging alone.
    if (gesture) { event.preventDefault(); event.stopImmediatePropagation(); }
  };
  const scroll = () => { if (gesture && !gesture.dragging && !gesture.scrolling) cancel(); };
  const visibility = () => { if (doc.hidden) cancel(); };
  list.addEventListener('touchstart', start, { passive:false });
  list.addEventListener('scroll', scroll, { passive:true });
  doc.addEventListener('touchstart', multiStart, { capture:true, passive:true });
  doc.addEventListener('touchmove', move, { capture:true, passive:false });
  doc.addEventListener('touchend', end, { capture:true, passive:false });
  doc.addEventListener('touchcancel', cancel, true);
  doc.addEventListener('contextmenu', context, true);
  doc.addEventListener('click', click, true);
  doc.addEventListener('dragstart', nativeDrag, true);
  doc.addEventListener('visibilitychange', visibility);
  win.addEventListener('blur', cancel);
  return () => {
    cancel();
    list.removeEventListener('touchstart', start);
    list.removeEventListener('scroll', scroll);
    doc.removeEventListener('touchstart', multiStart, true);
    doc.removeEventListener('touchmove', move, true);
    doc.removeEventListener('touchend', end, true);
    doc.removeEventListener('touchcancel', cancel, true);
    doc.removeEventListener('contextmenu', context, true);
    doc.removeEventListener('click', click, true);
    doc.removeEventListener('dragstart', nativeDrag, true);
    doc.removeEventListener('visibilitychange', visibility);
    win.removeEventListener('blur', cancel);
  };
}
