(function () {
  if (window !== window.top || document.getElementById('epigram')) return;
  const bridge = window.EpigramBridge;
  const key = '%TOKEN%';

  if (!CSS.supports('selector(:has(a))')) {
    bridge.toast(key, 'Update Android System WebView, otherwise hiding will not work');
  }

  // WebView cannot save files that the page creates, so they go to the app in chunks.
  function toBase64(bytes) {
    let text = '';
    for (let i = 0; i < bytes.length; i += 32768) text += String.fromCharCode.apply(null, bytes.subarray(i, i + 32768));
    return btoa(text);
  }
  async function save(url, name) {
    let id = 0;
    let ok = false;
    try {
      const response = await fetch(url);
      if (!response.ok) throw new Error('HTTP ' + response.status);
      id = bridge.saveStart(key, name, response.headers.get('content-type') || '');
      if (!id) throw new Error('save');
      const reader = response.body.getReader();
      for (;;) {
        const { done, value } = await reader.read();
        if (done) break;
        for (let i = 0; i < value.length; i += 524288) {
          if (!bridge.saveChunk(key, id, toBase64(value.subarray(i, i + 524288)))) throw new Error('save');
        }
      }
      ok = true;
    } catch (e) { /* reported below */ }
    if (id) bridge.saveEnd(key, id, ok);
    bridge.toast(key, ok ? 'Saved to Downloads: ' + name : 'Could not save the file');
  }
  function isFile(a) {
    return a && a.hasAttribute('download') && /^(blob|data|https?):/.test(a.href) &&
      (!/^http/.test(a.href) || new URL(a.href).origin === location.origin);
  }
  document.addEventListener('click', (event) => {
    const a = event.target instanceof Element && event.target.closest('a[download]');
    if (!isFile(a)) return;
    event.preventDefault();
    save(a.href, a.download || 'file');
  }, true);
  const click = HTMLAnchorElement.prototype.click;
  HTMLAnchorElement.prototype.click = function () {
    // A link outside the document never triggers the listener above.
    if (!this.isConnected && isFile(this)) save(this.href, this.download || 'file');
    else click.call(this);
  };

  const GM_getValue = (name, fallback) => bridge.getList(key) || fallback;
  const GM_setValue = (name, value) => bridge.setList(key, String(value));
  // The app asks GitHub for the newest published version at most once a day, on another thread;
  // while it asks, the answer is "wait".
  const EPIGRAM_APP = {
    version: bridge.appVersion(key),
    latest: () => new Promise((resolve) => {
      const ask = (tries) => {
        const answer = bridge.latestVersion(key);
        if (answer === 'wait' && tries < 24) setTimeout(() => ask(tries + 1), 5000);
        else resolve(answer === 'wait' ? '' : answer);
      };
      ask(0);
    }),
  };
  /*%SCRIPT%*/
})();
