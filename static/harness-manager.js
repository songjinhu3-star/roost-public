(() => {
  const manager = document.querySelector('#harness-manager');
  const nav = manager.querySelector('nav');
  const content = manager.querySelector('[data-content]');
  const plugins = manager.querySelector('[data-plugins]');
  const status = manager.querySelector('[role=status]');
  const titles = {orchestration:'오케스트레이션', hooks:'훅', skills:'스킬', plugins:'플러그인'};
  let selected = 'orchestration';
  let revision = 0;

  async function settings(change) {
    const response = await fetch('/api/study-workspace/harness', change ? {
      method:'POST', headers:{'Content-Type':'application/json', 'X-Notes-Client':'local'},
      body:JSON.stringify(change)
    } : {cache:'no-store'});
    if (!response.ok) throw Error('설정을 불러오거나 저장하지 못했어요. 다시 시도해 주세요.');
    return response.json();
  }
  function draw(items) {
    content.replaceChildren();
    for (const item of items.filter(item => item.group === selected)) {
      const row = document.createElement('label');
      const text = document.createElement('span');
      const title = document.createElement('strong');
      title.textContent = item.label;
      const description = document.createElement('small');
      description.textContent = item.guide;
      text.append(title);
      let details;
      if (selected === 'skills') {
        details = document.createElement('details');
        const summary = document.createElement('summary');
        summary.textContent = '실행 지침';
        details.append(summary, description);
      } else text.append(description);
      if (item.enabled && item.missing.length) {
        const note = document.createElement('small');
        note.className = 'hm-dependency';
        note.textContent = '사용하려면 켜기 · ' + item.missing.join(', ');
        text.append(note);
      }
      const toggle = document.createElement('input');
      toggle.type = 'checkbox';
      toggle.setAttribute('role','switch');
      toggle.setAttribute('aria-label',item.label);
      toggle.checked = item.enabled;
      toggle.onchange = async () => {
        const ticket = ++revision;
        content.inert = true;
        try {
          const updated = await settings({id:item.id, enabled:toggle.checked});
          if (ticket !== revision) return;
          draw(updated);
          content.inert = false;
          content.querySelector('[aria-label="'+CSS.escape(item.label)+'"]')?.focus();
          status.textContent = '저장했어요. 다음 응답부터 적용됩니다.';
        } catch (error) {
          if (ticket === revision) {toggle.checked = item.enabled;status.textContent = error.message;}
        } finally {if (ticket === revision) content.inert = false;}
      };
      row.append(text, toggle);
      const entry = document.createElement('article');
      entry.append(row);
      if (details) entry.append(details);
      content.append(entry);
    }
  }
  async function show(group) {
    const ticket = ++revision;
    selected = group;
    manager.querySelector('.hm-pane h3').textContent = titles[group];
    manager.querySelector('.hm-pane').scrollTop = 0;
    content.inert = false;
    status.textContent = '';
    for (const button of nav.children) button.setAttribute('aria-pressed', button.dataset.group === group);
    plugins.hidden = group !== 'plugins';
    content.hidden = !plugins.hidden;
    try {
      if (!plugins.hidden) {await window.harnessPlugins.mount(plugins);return;}
      window.harnessPlugins.unmount();
      content.replaceChildren();
      const items = await settings();
      if (ticket === revision) draw(items);
    } catch (error) {if (ticket === revision) status.textContent = error.message;}
  }
  for (const [group, title] of Object.entries(titles)) {
    const button = document.createElement('button');
    button.type = 'button';
    button.textContent = title;
    button.dataset.group = group;
    button.onclick = () => show(group);
    nav.append(button);
  }
  function sync(event) {
    const open = location.hash === '#harness';
    if (open === !manager.hidden) return;
    manager.hidden = !open;
    if (open) {
      if (event && ['#space','#agent','#split'].includes(new URL(event.oldURL).hash)) {
        history.replaceState({...history.state,harnessReturn:true}, '');
      }
      show(selected);
    } else {
      ++revision;
      window.harnessPlugins.unmount();
    }
  }
  manager.querySelector('[data-harness-close]').onclick = () => {
    if (history.state?.harnessReturn) history.back();
    else location.replace('#space');
  };
  window.addEventListener('hashchange', sync);
  document.addEventListener('DOMContentLoaded', () => queueMicrotask(sync));
})();
