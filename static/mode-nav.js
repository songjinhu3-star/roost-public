(() => {
  'use strict';
  const sidebar = document.querySelector('.shell > .sidebar');
  const drawer = document.querySelector('#workspace-drawer');
  const drawerButton = document.querySelector('#drawer-open');
  const toggle = document.createElement('button');
  const wide = matchMedia('(min-width:800px)');
  let roomOpen = wide.matches;

  toggle.id = 'mode-sidebar-toggle';
  toggle.type = 'button';
  toggle.innerHTML = drawerButton?.innerHTML ?? '<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="1.7" aria-hidden="true"><rect x="3" y="4" width="18" height="16" rx="3"/><path d="M10 4v16"/></svg>';
  document.querySelector('.app-rail .sa-toggle').after(toggle);

  const agentVisible = () => ['#agent', '#split', '#bots'].includes(location.hash);
  function sync() {
    const agent = agentVisible();
    const open = agent ? drawer.open : roomOpen;
    toggle.hidden = !agent;
    toggle.setAttribute('aria-controls', drawer.id);
    toggle.setAttribute('aria-expanded', String(open));
    toggle.title = (location.hash === '#bots' ? '봇' : agent ? '에이전트' : '강의여백') + ' 사이드바 ' + (open ? '접기' : '열기');
    toggle.setAttribute('aria-label', toggle.title);
    document.body.classList.toggle('room-menu-closed', !roomOpen);
  }
  toggle.onclick = () => {
    if (agentVisible()) drawerButton.click();
    else return;
    sync();
  };
  wide.addEventListener('change', () => { roomOpen = wide.matches; sync(); });
  window.addEventListener('hashchange', () => {
    if (!wide.matches) roomOpen = false;
    sync();
  });
  document.addEventListener('keydown', event => {
    if (location.hash === '#classroom' && !wide.matches && roomOpen &&
        event.key === 'Escape' && !document.querySelector('dialog:modal')) {
      roomOpen = false;
      sync();
      toggle.focus();
    }
  });
  if (drawer) new MutationObserver(sync).observe(drawer, {attributes:true, attributeFilter:['open']});
  sync();
})();
