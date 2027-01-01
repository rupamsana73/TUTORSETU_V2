/* TutorSetu global JS: toasts, CSRF for fetch, small UX helpers. */
(function () {
    "use strict";

    // Auto-dismiss toasts after 4s
    document.querySelectorAll(".toast").forEach(function (el) {
        setTimeout(function () {
            el.classList.remove("show");
        }, 4000);
    });

    // CSRF helper for fetch() calls
    window.tsGetCsrf = function () {
        var match = document.cookie.match(/csrftoken=([^;]+)/);
        return match ? match[1] : "";
    };

    window.tsFetch = function (url, options) {
        options = options || {};
        options.headers = Object.assign(
            { "X-CSRFToken": window.tsGetCsrf() },
            options.headers || {}
        );
        options.credentials = "same-origin";
        return fetch(url, options);
    };

    // Close mobile navbar collapse on link tap
    document.querySelectorAll("#mainNav .nav-link:not(.dropdown-toggle)").forEach(function (link) {
        link.addEventListener("click", function () {
            var collapse = document.getElementById("mainNav");
            if (collapse && collapse.classList.contains("show") && window.bootstrap) {
                window.bootstrap.Collapse.getOrCreateInstance(collapse).hide();
            }
        });
    });

    // Confirm buttons: data-confirm="message"
    document.querySelectorAll("[data-confirm]").forEach(function (el) {
        el.addEventListener("click", function (e) {
            if (!window.confirm(el.getAttribute("data-confirm"))) {
                e.preventDefault();
            }
        });
    });
})();

if ("IntersectionObserver" in window && !matchMedia("(prefers-reduced-motion: reduce)").matches) {
    const observer = new IntersectionObserver(entries => {
        for (const entry of entries) {
            if (!entry.isIntersecting) continue;
            entry.target.classList.add("rise-in");
            observer.unobserve(entry.target);
        }
    }, {threshold: 0.08});
    document.querySelectorAll("[data-rise]").forEach(section => observer.observe(section));
}

// Avoid duplicate account submissions on a slow connection.
if (location.pathname === "/login/" || location.pathname.startsWith("/register/")) {
    const form = document.querySelector("main form[method=post]:not([data-google-login])");
    const submit = form?.querySelector("button[type=submit]");
    if (submit) {
        form.addEventListener("submit", event => {
            if (submit.disabled) event.preventDefault();
            else submit.disabled = true;
        });
        window.addEventListener("pageshow", () => { submit.disabled = false; });
    }
}

document.querySelectorAll("[data-password-toggle]").forEach(function (label) {
    const toggle = label.querySelector("input");
    const field = document.getElementById(toggle.getAttribute("aria-controls"));
    if (!field) return;
    label.hidden = false;
    toggle.checked = false;
    toggle.addEventListener("change", function () {
        field.type = toggle.checked ? "text" : "password";
    });
});

// Show the welcome once per tab without blocking navigation or form submission.
(() => {
    const intro = document.querySelector('.ts-intro');
    if (!intro) return;
    const key = 'tutorsetu.welcome.v1';
    try {
        if (sessionStorage.getItem(key) || location.hash || window.scrollY ||
            navigator.userActivation?.hasBeenActive || !matchMedia('(prefers-reduced-motion: no-preference)').matches) {
            intro.remove();
            return;
        }
        sessionStorage.setItem(key, '1');
    } catch {
        intro.remove();
        return;
    }
    function dismiss() {
        clearTimeout(fallback);
        intro.remove();
        document.removeEventListener('keydown', dismiss);
        window.removeEventListener('pagehide', dismiss);
    }
    const fallback = setTimeout(dismiss, 2000);
    intro.addEventListener('pointerdown', dismiss);
    intro.addEventListener('animationend', event => {
        if (event.target === intro) dismiss();
    });
    document.addEventListener('keydown', dismiss);
    window.addEventListener('pagehide', dismiss);
    intro.hidden = false;
})();

// Keep native navigation, history and form validation. Only show slow transitions.
(() => {
    const tabs = document.querySelector('.feed-tabs');
    let delay, expiry, placeholder, pending;
    const main = document.querySelector('#main-content');
    const nav = document.querySelector('.ts-navbar');
    const card = '<div><i></i><b></b><b></b><b></b><b></b><b></b></div>';
    const root = document.documentElement;
    const status = document.createElement('div');
    status.className = 'visually-hidden';
    status.setAttribute('role', 'status');
    document.body.append(status);

    function reset() {
        clearTimeout(delay);
        clearTimeout(expiry);
        root.classList.remove('ts-navigating');
        pending?.classList.remove('ts-pending');
        if (placeholder?.classList.contains('page-wait')) {
            document.querySelectorAll('[data-ts-waiting]').forEach(el => {
                el.inert = false;
                el.removeAttribute('data-ts-waiting');
            });
        }
        placeholder?.remove();
        placeholder = null;
        status.textContent = '';
    }
    function begin(link, destination, showPage = true) {
        reset();
        pending = link;
        delay = setTimeout(() => {
            root.classList.add('ts-navigating');
            status.textContent = link ? 'Loading ' + link.textContent.trim() : 'Loading page';
            if (link) {
                link.classList.add('ts-pending');
                placeholder = document.createElement('div');
                placeholder.className = 'ts-skeleton';
                placeholder.setAttribute('aria-hidden', 'true');
                placeholder.innerHTML = card.repeat(2);
                tabs.after(placeholder);
                return;
            }
            if (!showPage || !main || document.querySelector('.modal.show, .offcanvas.show')) return;
            placeholder = document.createElement('div');
            placeholder.className = 'page-wait';
            placeholder.setAttribute('aria-hidden', 'true');
            const path = destination.pathname;
            const compact = /^\/(login|register|password-reset)(\/|$)/.test(path);
            if (compact) placeholder.classList.add('page-wait-compact');
            const top = nav?.getBoundingClientRect().bottom || 0;
            placeholder.style.top = Math.max(0, Math.min(top, 90)) + 'px';
            placeholder.innerHTML = '<div class="wait-wrap"><div class="wait-heading"></div>' +
                '<div class="ts-skeleton">' + card.repeat(compact ? 1 : 4) + '</div></div>';
            for (const el of [main, document.querySelector('.ts-footer')]) {
                if (!el || el.inert) continue;
                el.dataset.tsWaiting = '';
                el.inert = true;
            }
            document.body.append(placeholder);
        }, 160);
        expiry = setTimeout(reset, 15000);
    }
    for (const name of ['pageshow', 'pagehide', 'offline']) window.addEventListener(name, reset);
    window.addEventListener('keydown', e => { if (e.key === 'Escape') reset(); });
    if (window.navigation) {
        window.navigation.addEventListener('navigate', e => {
            reset();
            const url = new URL(e.destination.url);
            if (e.hashChange || e.downloadRequest != null || url.origin !== location.origin ||
                url.pathname.startsWith('/media/') || e.destination.sameDocument) return;
            const link = tabs && [...tabs.querySelectorAll('a')].find(a => a.href === url.href);
            begin(link, url, !e.formData);
            e.signal.addEventListener('abort', reset, {once: true});
        });
    } else {
        window.addEventListener('click', e => {
            const a = e.target.closest?.('a[href]');
            if (!a || e.defaultPrevented || e.button || e.ctrlKey || e.metaKey || e.shiftKey ||
                e.altKey || a.target || a.hasAttribute('download') || (a.hash && a.pathname === location.pathname && a.search === location.search) ||
                a.origin !== location.origin || a.pathname.startsWith('/media/')) return;
            begin(tabs?.contains(a) ? a : null, a);
        });
        window.addEventListener('submit', e => {
            if (e.defaultPrevented || e.target.target) return;
            const url = new URL(e.target.action);
            if (url.origin === location.origin) begin(null, url, e.target.method === 'get');
        });
    }
})();

for (const link of document.querySelectorAll('.ts-bottom-nav a, .ts-navbar a.nav-link')) {
    if (link.pathname === location.pathname && !link.hash) link.setAttribute('aria-current', 'page');
}
