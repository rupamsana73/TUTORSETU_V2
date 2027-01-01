// Refresh only on a page actually served by Django. No background wake-ups.
try { document.cookie = 'ts_recent=1; Path=/; Max-Age=600; Secure; SameSite=Lax'; } catch {}

(() => {
  const item = document.querySelector('#install-item');
  if (!item || !('serviceWorker' in navigator) || !isSecureContext) return;
  navigator.serviceWorker.register('/sw.js', {updateViaCache:'none'}).catch(() => {});
  const installed = () => matchMedia('(display-mode: standalone)').matches || navigator.standalone;
  if (installed()) return;
  let offer;
  const ios = /iPhone|iPod|iPad/.test(navigator.userAgent) ||
    (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);
  if (ios || /Android/.test(navigator.userAgent)) item.hidden = false;
  window.addEventListener('beforeinstallprompt', event => {
    event.preventDefault();
    offer = event;
    item.hidden = false;
  });
  window.addEventListener('appinstalled', () => { item.hidden = true; offer = null; });
  document.querySelector('#install-app').addEventListener('click', async () => {
    if (!offer) {
      alert(ios ? 'Open TutorSetu in Safari. Tap Share, then Add to Home Screen and Add.' :
        'Open TutorSetu in Chrome. Tap the menu, then Add to Home screen or Install app.');
      return;
    }
    const prompt = offer;
    offer = null;
    await prompt.prompt();
    if ((await prompt.userChoice).outcome === 'accepted') item.hidden = true;
  });
})();

// Only while an installed app is on screen. Never poll from a background worker.
if (matchMedia('(display-mode: standalone)').matches || navigator.standalone) {
  let last = Date.now();
  const wake = () => {
    if (document.visibilityState !== 'visible' || !navigator.onLine || Date.now()-last < 600000) return;
    last = Date.now();
    fetch('/healthz/', {cache:'no-store', credentials:'omit'}).catch(() => {});
  };
  document.addEventListener('visibilitychange', wake);
  window.addEventListener('online', wake);
  setInterval(wake, 60000);
}
