const bridge = window.chrome.webview;
const terminal = new Terminal({
  cursorBlink: true, fontFamily: 'Consolas, "Malgun Gothic", monospace',
  fontSize: 14, scrollback: 5000, screenReaderMode: true,
  theme: { background: '#ffffff', foreground: '#18201d', cursor: '#18201d', selectionBackground: '#cfe1f4' }
});
const fit = new FitAddon.FitAddon();
terminal.loadAddon(fit);
terminal.open(document.getElementById('terminal'));
function send(message) { const ascii = JSON.stringify(message).replace(/[^\x00-\x7f]/g, ch =>
  "\\u" + ch.charCodeAt(0).toString(16).padStart(4, "0"));
  bridge.postMessage(ascii); }
// Let WebView2 deliver clipboard text through the standard paste event.
terminal.attachCustomKeyEventHandler(event =>
  !(event.ctrlKey && !event.altKey && event.key.toLowerCase() === "v"));
terminal.onData(data => send({type: 'input', data}));
terminal.onResize(({cols, rows}) => send({type: 'resize', cols, rows}));
bridge.addEventListener('message', ({data}) => {
  if (data.startsWith('!')) terminal.writeln('\r\n' + data.slice(1));
  else terminal.write(Uint8Array.from(atob(data), ch => ch.charCodeAt(0)));
});
bridge.postMessage('ready');
new ResizeObserver(() => {
  if (document.body.clientWidth && document.body.clientHeight) fit.fit();
}).observe(document.body);
terminal.focus();
