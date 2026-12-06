(() => {
  'use strict';
  async function api(path,body,method){const opts={headers:{'X-Notes-Client':'local'},method:method||(body?'POST':'GET')};if(body instanceof FormData)opts.body=body;else if(body){opts.headers['Content-Type']='application/json';opts.body=JSON.stringify(body)}const r=await fetch('/api'+path,opts),d=await r.json();if(r.status===401){location.assign('/login');throw Error('다시 로그인해 주세요.')}if(!r.ok)throw Error(typeof d.detail==='string'?d.detail:'입력값을 확인하세요.');return d}


  const get = id => document.getElementById(id);
  const dialog = get('chatgpt-dialog');
  const message = get('chatgpt-message');
  const state = get('provider-state');
  const refreshButton = get('chatgpt-refresh');
  let openChatSettings;
  const addProvider = get('provider-add');
  const providerList = get('provider-list');
  let providerRows = [];
  let showCatalog = false;
  let providerLoad = null;

  function providerButton(label, action) {
    const button = document.createElement('button');
    button.type = 'button';
    button.textContent = label;
    button.onclick = action;
    return button;
  }

  function renderProviders() {
    const rows = providerRows.filter(provider => provider.enabled || showCatalog);
    addProvider.setAttribute('aria-expanded', String(showCatalog));
    addProvider.textContent = showCatalog ? '목록 접기' : '＋ 추가';
    providerList.replaceChildren();
    for (const provider of rows) {
      const entry = document.createElement('div');
      entry.className = 'provider-entry';
      const header = document.createElement('div');
      header.className = 'provider-entry-main';
      const label = document.createElement('span');
      const title = document.createElement('strong');
      title.textContent = provider.name;
      const detail = document.createElement('small');
      detail.textContent = provider.status === 'ready'
        ? '로그인 확인 · 모델 ' + provider.models + '개'
        : provider.status === 'login' ? '로그인 필요' : 'Pi 상태 확인 필요';
      label.append(title, detail);
      const change = providerButton(provider.enabled ? '목록에서 제거' : '추가', async () => {
        change.disabled = true;
        try {
          await api('/study-workspace/providers', {id: provider.id, enabled: !provider.enabled});
          setMessage(provider.enabled ? '에이전트 선택 목록에서 제거했습니다.' : '프로바이더를 추가했습니다.');
          await refreshProviders(true);
        } catch {
          change.disabled = false;
          setMessage('프로바이더 목록을 변경하지 못했습니다.', true);
        }
      });
      change.setAttribute('aria-label', provider.name + (provider.enabled ? ' 목록에서 제거' : ' 추가'));
      header.append(label, change);
      entry.append(header);
      if (provider.enabled && provider.status !== 'ready') {
        const help = document.createElement('p');
        help.textContent = '서버 PC의 PowerShell에서 아래 로그인 명령을 실행한 뒤 연결을 확인하세요.';
        const command = document.createElement('code');
        command.textContent = provider.command;
        const copy = providerButton('PowerShell 명령 복사', async () => {
          try {
            await navigator.clipboard.writeText(provider.powershell);
            setMessage('PowerShell 명령을 복사했습니다.');
          } catch {
            command.textContent = provider.powershell;
          }
        });
        entry.append(help, command, copy);
      }
      providerList.append(entry);
    }
  }

  function refreshProviders(notify = false) {
    if (document.documentElement.hasAttribute('data-classroom-app')) return Promise.resolve();
    if (!providerLoad) {
      providerLoad = api('/study-workspace/providers').then(rows => {
        providerRows = rows;
        renderProviders();
      }).catch(() => {
        providerList.textContent = '프로바이더 목록을 확인하지 못했습니다. 연결 확인을 눌러 다시 시도하세요.';
      }).finally(() => { providerLoad = null; });
    }
    return providerLoad.then(() => {
      if (notify) window.dispatchEvent(new Event('desk-providers-changed'));
    });
  }

  function setMessage(text, error = false) {
    message.textContent = text;
    message.classList.toggle('provider-error', error);
  }

  async function refresh() {
    refreshButton.disabled = true;
    try {
      const result = await api('/study-workspace/models');
      const ready = result.models.some(model => !model.provider || model.provider === 'openai-codex');
      state.textContent = ready ? '연결됨' : '로그인 확인 필요';
      state.dataset.state = ready ? 'ready' : 'attention';
    } catch {
      state.textContent = '연결 확인 실패';
      state.dataset.state = 'attention';
    } finally {
      refreshButton.disabled = false;
    }
  }

  function open(chatSettings) {
    if (typeof chatSettings === 'function') openChatSettings = chatSettings;
    get('provider-chat-model').parentElement.hidden = !openChatSettings;
    if (dialog.open) return;
    dialog.showModal();
    refresh();
    refreshProviders();
  }

  get('open-chatgpt').onclick = () => open();
  get('chatgpt-close').onclick = () => dialog.close();
  refreshButton.onclick = () => Promise.all([refresh(true), refreshProviders(true)]);
  addProvider.onclick = () => {
    showCatalog = !showCatalog;
    renderProviders();
    if (showCatalog && !providerRows.length) {
      providerList.textContent = '프로바이더를 확인하는 중…';
      refreshProviders();
    }
  };
  get('provider-chat-model').onclick = () => {
    dialog.close();
    openChatSettings?.();
  };
  window.SubscriptionUI = {open};
})();
