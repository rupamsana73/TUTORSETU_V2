(() => {
  const box = document.getElementById('chat-box');
  const status = document.getElementById('chat-status');
  if (!box) return;
  box.scrollTop = box.scrollHeight;
  let previous = null;
  let delay = 5000;
  async function refresh() {
    if (!document.hidden) {
      try {
        const response = await fetch('?fragment=messages', {
          cache: 'no-store', redirect: 'error', signal: AbortSignal.timeout(12000)
        });
        if (!response.ok) throw Error();
        const html = await response.text();
        if (html !== previous) {
          const bottom = box.scrollHeight - box.scrollTop - box.clientHeight < 64;
          box.innerHTML = html;
          if (bottom) box.scrollTop = box.scrollHeight;
          previous = html;
        }
        status.textContent = '';
        delay = 5000;
      } catch {
        status.textContent = 'Updates paused. Reconnecting… Refresh if your session expired.';
        delay = Math.min(60000, delay * 2);
      }
    }
    window.setTimeout(refresh, delay);
  }
  window.setTimeout(refresh, delay);
})();
