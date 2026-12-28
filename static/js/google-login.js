(() => {
    const form = document.querySelector('[data-google-login]');
    if (!form) return;
    const status = form.querySelector('[data-google-status]');
    const slot = form.querySelector('[data-google-button]');
    const unavailable = () => {
        status.hidden = false;
        status.textContent = 'Google sign-in is unavailable. Try opening this page in Chrome or Safari.';
    };
    const timer = setTimeout(unavailable, 12000);
    const script = document.createElement('script');
    script.src = 'https://accounts.google.com/gsi/client';
    script.onerror = unavailable;
    script.onload = () => {
        try {
            google.accounts.id.initialize({
                client_id: form.dataset.client,
                nonce: form.elements.nonce.value,
                ux_mode: 'popup',
                auto_select: false,
                async callback(response) {
                    if (!response.credential) return unavailable();
                    if (form.dataset.busy) return;
                    form.dataset.busy = '1';
                    slot.replaceChildren();
                    status.hidden = false;
                    status.textContent = 'Checking your Google account…';
                    try {
                        const body = new FormData(form);
                        body.set('credential', response.credential);
                        const result = await fetch(form.action, {
                            method: 'POST', body, mode: 'same-origin', redirect: 'error',
                            headers: {'X-TutorSetu-Popup': '1'}
                        });
                        if (!result.ok) throw new Error();
                        const {location: path} = await result.json();
                        if (typeof path !== 'string' || !path.startsWith('/')) throw new Error();
                        const target = new URL(path, location.origin);
                        if (target.origin !== location.origin) throw new Error();
                        location.assign(target.href);
                    } catch {
                        status.textContent = 'Could not complete Google sign-in. Refresh the page and try again.';
                    }
                }
            });
            google.accounts.id.renderButton(slot, {
                type: 'standard', text: 'continue_with', theme: 'outline',
                size: 'large', shape: 'pill', width: Math.min(360, slot.clientWidth)
            });
            clearTimeout(timer);
            status.hidden = true;
        } catch {
            unavailable();
        }
    };
    document.head.appendChild(script);
})();
