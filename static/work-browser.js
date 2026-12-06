(() => {
  function browserUrl(raw) {
    const value = raw.trim();
    const url = new URL(/^[a-z][\w+.-]*:/i.test(value) ? value : 'https://' + value);
    if (url.protocol !== 'https:' || url.username || url.password || url.origin === location.origin) {
      throw new Error('외부 HTTPS 주소를 입력하세요.');
    }
    return url;
  }

  window.deskCreateBrowser = (section, setTitle, initialUrl) => {
    section.setAttribute('data-web', '');
    section.innerHTML = `<form class="wb-nav">
      <button type="button" data-back aria-label="뒤로">←</button>
      <button type="button" data-forward aria-label="앞으로">→</button>
      <button type="button" data-reload aria-label="새로고침">↻</button>
      <input aria-label="웹 주소" placeholder="웹 주소 입력" required>
      <button>이동</button>
    </form><div class="wb-pages"></div>
    <small class="wb-foot"><a target="_blank" rel="noopener noreferrer" hidden>현재 주소를 새 창에서 열기</a></small>`;
    const get = selector => section.querySelector(selector);
    const form = get('form'), input = get('input'), link = get('a');
    const back = get('[data-back]'), forward = get('[data-forward]'), reload = get('[data-reload]');
    const frame = document.createElement('iframe');
    frame.title = '작업 브라우저';
    frame.sandbox = 'allow-scripts allow-forms';
    frame.referrerPolicy = 'no-referrer';
    frame.hidden = true;
    get('.wb-pages').append(frame);
    const history = [];
    let index = -1;
    function navigate(next) {
      if (next < 0 || next >= history.length) return;
      index = next;
      const url = history[index];
      input.value = link.href = frame.src = url.href;
      frame.hidden = link.hidden = false;
      back.disabled = index === 0;
      forward.disabled = index + 1 === history.length;
      reload.disabled = false;
      setTitle(url.hostname);
    }
    function visit(url) {
      if (history[index]?.href !== url.href) {
        history.splice(index + 1, history.length, url);
        index++;
      }
      navigate(index);
    }
    back.disabled = forward.disabled = reload.disabled = true;
    back.onclick = () => navigate(index - 1);
    forward.onclick = () => navigate(index + 1);
    reload.onclick = () => navigate(index);
    form.onsubmit = event => {
      event.preventDefault();
      try { visit(browserUrl(input.value)); }
      catch { input.setCustomValidity('외부 HTTPS 주소를 입력하세요.'); input.reportValidity(); }
    };
    input.oninput = () => input.setCustomValidity('');
    if (initialUrl) visit(initialUrl instanceof URL ? initialUrl : browserUrl(initialUrl));
    return {
      snapshot: () => ({host:history[index]?.hostname || '',back:index>0,forward:index+1<history.length}),
      act(op,url) {
        if (op==='visit') {
          try { visit(browserUrl(url)); }
          catch { input.setCustomValidity('외부 HTTPS 주소를 입력하세요.'); input.reportValidity(); }
        }
        else if (op==='back' && index>0) navigate(index-1);
        else if (op==='forward' && index+1<history.length) navigate(index+1);
        else if (op==='reload' && index>=0) navigate(index);
      }
    };
  };

  if (!window.chrome?.webview) {
    window.deskOpenBrowser = raw => {
      try { window.deskOpenWorkTab?.('web', browserUrl(raw)); }
      catch { /* Ignore invalid external links. */ }
    };
  }
})();
