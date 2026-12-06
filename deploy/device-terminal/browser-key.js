async function initBrowserIdentity() {
  const create = document.getElementById('createkey');
  const connect = document.getElementById('usekey');
  const panel = document.getElementById('enrolled');
  const output = document.getElementById('pubkey');
  const db = await new Promise((resolve,reject) => {
    const open = indexedDB.open('lecture-margin-device-identity',1);
    open.onupgradeneeded = () => open.result.createObjectStore('keys');
    open.onsuccess = () => resolve(open.result);
    open.onerror = () => reject(open.error);
  }).catch(() => null);
  if (!db) { create.disabled = true; create.textContent = '이 브라우저에서 기기 키 저장을 사용할 수 없어요'; return; }

  function load() {
    return new Promise((resolve,reject) => {
      const req = db.transaction('keys').objectStore('keys').get('windows-ssh');
      req.onsuccess = () => resolve(req.result);
      req.onerror = () => reject(req.error);
    });
  }
  function store(pair) {
    return new Promise((resolve,reject) => {
      const tx = db.transaction('keys','readwrite');
      tx.objectStore('keys').add(pair,'windows-ssh');
      tx.oncomplete = resolve;
      tx.onabort = () => reject(tx.error);
    });
  }
  async function display(pair) {
    if (!pair || pair.privateKey.extractable) return;
    const raw = new Uint8Array(await crypto.subtle.exportKey('raw',pair.publicKey));
    const name = new TextEncoder().encode('ssh-ed25519');
    const wire = new Uint8Array(8+name.length+raw.length);
    const sizes = new DataView(wire.buffer);
    sizes.setUint32(0,name.length); wire.set(name,4);
    sizes.setUint32(4+name.length,raw.length); wire.set(raw,8+name.length);
    const digest = new Uint8Array(await crypto.subtle.digest('SHA-256',wire));
    const b64 = data => btoa(String.fromCharCode(...data));
    output.value = 'ssh-ed25519 ' + b64(wire) + ' lecture-device-' + b64(digest).slice(0,8);
    document.getElementById('fingerprint').textContent = 'SHA256:' + b64(digest).replace(/=+$/,'');
    create.hidden = true; panel.hidden = false; connect.disabled = false;
    connect.onclick = () => {
      connect.disabled = true;
      openDeviceSession(raw,'',pins,80,24,pair.privateKey);
    };
    document.getElementById('copykey').onclick = async () => {
      try { await navigator.clipboard.writeText(output.value); showStatus('공개 키를 복사했어요.'); }
      catch { output.focus(); output.select(); showStatus('선택된 공개 키를 복사해 주세요.'); }
    };
  }
  create.onclick = async () => {
    create.disabled = true;
    try {
      let pair = await load();
      if (!pair) {
        pair = await crypto.subtle.generateKey('Ed25519',false,['sign','verify']);
        try { await store(pair); }
        catch (error) { if(error?.name !== 'ConstraintError') throw error; pair=await load(); }
      }
      await display(pair);
      showStatus('공개 키를 설정한 Windows 계정에 등록한 뒤 연결해 주세요.');
    } catch { showStatus('이 브라우저에서는 기기 키를 만들거나 보관할 수 없어요. 기존 SSH 키 파일을 이용해 주세요.'); }
    finally { create.disabled = false; }
  };
  try { await display(await load()); create.disabled = false; }
  catch { showStatus('이 기기에 저장된 키를 읽지 못했어요.'); }
}
