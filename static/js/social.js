// Keep like/save actions on the current page. HTML forms work without JavaScript.
document.addEventListener('submit', async event => {
    const form = event.target;
    const action = form.dataset.reaction;
    if (!action || !window.fetch) return;
    event.preventDefault();
    const button = form.querySelector('button');
    if (button.disabled) return;
    button.disabled = true;
    try {
        const response = await fetch(form.action, {
            method: 'POST', body: new FormData(form), mode: 'same-origin',
            redirect: 'error', headers: {'X-Feed-Action': '1'}
        });
        if (!response.ok) throw new Error();
        const data = await response.json();
        const on = button.getAttribute('aria-pressed') !== 'true';
        const like = action === 'like';
        const icon = document.createElement('i');
        icon.className = 'bi bi-' + (like ? 'heart' : 'bookmark') + (on ? '-fill' : '');
        const label = like ? (on ? ' Liked ' : ' Like ') + data.likes : (on ? ' Saved' : ' Save');
        button.replaceChildren(icon, label);
        if (on) icon.classList.add("ts-confirmed");
        button.setAttribute('aria-pressed', String(on));
        form.action = new URL('../' + (on ? 'un' : '') + action + '/', form.action).href;
    } catch {
        button.textContent = 'Retry';
    } finally {
        button.disabled = false;
    }
});
