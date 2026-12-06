(() => {
  'use strict';
  const desktop = document.getElementById('space-desktop');
  const rail = document.querySelector('.app-rail');
  const positions = new Map();
  const orderKey = 'space-desktop.rail-order';
  let lastOrder = '';
  try { lastOrder = localStorage.getItem(orderKey) || ''; } catch {}
  function applyOrder(order) {
    const links = [...rail.querySelectorAll('a[data-space-app]')];
    const sorted = order.map(id => links.find(link => link.dataset.spaceApp === id));
    if (sorted.length !== links.length || new Set(sorted).size !== links.length || sorted.some(link => !link)) return;
    if (sorted.some((link, i) => link !== links[i])) rail.append(...sorted);
  }
  function syncOrder() {
    const order = [...positions].sort(([,a],[,b]) => a.y-b.y || a.x-b.x || a.slot-b.slot).map(([id]) => id);
    if (order.length !== rail.querySelectorAll('a[data-space-app]').length) return;
    applyOrder(order);
    const value = order.join(',');
    if (desktop.clientWidth && value !== lastOrder) {
      lastOrder = value;
      try { localStorage.setItem(orderKey, value); } catch {}
    }
  }
  function attach(icon, appId, slot, surface = desktop) {
  const controller = new AbortController();
  const key = 'space-desktop.position.' + appId;
  let saved = null;
  try {
    const position = JSON.parse(localStorage.getItem(key));
    if (Number.isFinite(position?.x) && Number.isFinite(position?.y)) saved = position;
  } catch { /* Use the first desktop slot when storage is unavailable. */ }

  if (surface === desktop) positions.set(appId,{x:saved?.x ?? 16 + slot*92, y:saved?.y ?? 16, slot});
  let drag = null;
  let suppressClick = false;

  function place(x, y) {
    const clamp = (value, max) => Math.max(0, Math.min(Math.round(value), max));
    const left = clamp(x, surface.clientWidth - icon.offsetWidth);
    const top = clamp(y, surface.clientHeight - icon.offsetHeight);
    icon.style.left = left + 'px';
    icon.style.top = top + 'px';
    return {x:left, y:top};
  }
  function snap(x, y) {
    function cell(value, available, step) {
      const origin = Math.min(16, Math.max(0, available));
      const last = Math.max(0, Math.floor((available - origin) / step));
      return origin + Math.min(last, Math.max(0, Math.round((value - origin) / step))) * step;
    }
    return place(cell(x, surface.clientWidth - icon.offsetWidth, icon.offsetWidth + 8),
                 cell(y, surface.clientHeight - icon.offsetHeight, icon.offsetHeight + 8));
  }
  function restore() {
    if (!surface.clientWidth || drag) return;
    const columns = Math.max(1,Math.floor((surface.clientWidth-16)/(icon.offsetWidth+8)));
    const x=16+(slot%columns)*(icon.offsetWidth+8), y=16+Math.floor(slot/columns)*(icon.offsetHeight+8);
    const point = snap(saved?.x ?? x, saved?.y ?? y);
    if (surface === desktop) {
      positions.set(appId,{...point,slot});
      syncOrder();
    }
  }
  function move(event) {
    if (drag?.id !== event.pointerId) return;
    const dx = event.clientX - drag.startX, dy = event.clientY - drag.startY;
    if (!drag.moving && Math.hypot(dx, dy) < 6) return;
    drag.moving = true;
    icon.classList.add('is-moving');
    drag.position = place(drag.left + dx, drag.top + dy);
  }
  function finish(commit) {
    if (!drag) return;
    const {id, moving, position} = drag;
    drag = null;
    suppressClick = moving || !commit;
    if (moving && commit) {
      saved = position;
      try { localStorage.setItem(key, JSON.stringify(saved)); } catch { /* Keep this session's position. */ }
    }
    if (icon.hasPointerCapture(id)) icon.releasePointerCapture(id);
    icon.classList.remove('is-moving');
    restore();
  }

  icon.addEventListener('dragstart', event => event.preventDefault());
  icon.addEventListener('contextmenu', event => { if (drag) event.preventDefault(); });
  icon.addEventListener('pointerdown', event => {
    if (!event.isPrimary || event.button !== 0) return;
    suppressClick = false;
    drag = {id:event.pointerId, startX:event.clientX, startY:event.clientY,
            left:icon.offsetLeft, top:icon.offsetTop, moving:false};
    icon.setPointerCapture(event.pointerId);
  });
  icon.addEventListener('pointermove', move);
  icon.addEventListener('pointerup', event => {
    if (drag?.id !== event.pointerId) return;
    move(event);
    finish(true);
  });
  for (const type of ['pointercancel','lostpointercapture']) {
    icon.addEventListener(type, event => { if (drag?.id === event.pointerId) finish(false); });
  }
  icon.addEventListener('click', event => {
    if (suppressClick && event.detail) event.preventDefault();
  });
  icon.addEventListener('keydown', event => {
    if (event.key === 'Escape') finish(false);
    if (appId === 'classroom' && event.key === 'Enter' && event.shiftKey) {
      event.preventDefault();
      location.hash = 'split';
    }
  });
  window.addEventListener('blur', () => finish(false),{signal:controller.signal});
  window.addEventListener('hashchange', () => { finish(false); restore(); },{signal:controller.signal});
  const observer=new ResizeObserver(restore);
  observer.observe(surface);
  observer.observe(icon);
  restore();
  return () => { controller.abort(); observer.disconnect(); };
  }
  window.attachSpaceIcon=attach;
  attach(document.getElementById('bots-app'),'bots',2);
  attach(document.getElementById('classroom-app'),'classroom',0);
  attach(document.getElementById('harness-app'),'harness-manager',1);
  if (!desktop.clientWidth && lastOrder) applyOrder(lastOrder.split(','));
  else syncOrder();
})();
