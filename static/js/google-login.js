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
                callback(response) {
                    if (!response.credential) return unavailable();
                    form.elements.credential.value = response.credential;
                    form.submit();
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
