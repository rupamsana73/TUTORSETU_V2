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
        placeholder?.remove();
        status.textContent = '';
    }
    function begin(link) {
        reset();
        pending = link;
        delay = setTimeout(() => {
            root.classList.add('ts-navigating');
            status.textContent = link ? 'Loading ' + link.textContent.trim() : 'Loading page';
            if (!link) return;
            link.classList.add('ts-pending');
            placeholder = document.createElement('div');
            placeholder.className = 'ts-skeleton';
            placeholder.setAttribute('aria-hidden', 'true');
            placeholder.innerHTML = '<div><i></i><b></b><b></b><b></b><b></b><b></b></div>'.repeat(2);
            tabs.after(placeholder);
        }, 180);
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
            begin(link);
            e.signal.addEventListener('abort', reset, {once: true});
        });
    } else {
        window.addEventListener('click', e => {
            const a = e.target.closest?.('a[href]');
            if (!a || e.defaultPrevented || e.button || e.ctrlKey || e.metaKey || e.shiftKey ||
                e.altKey || a.target || a.hasAttribute('download') || a.hash ||
                a.origin !== location.origin || a.pathname.startsWith('/media/')) return;
            begin(tabs?.contains(a) ? a : null);
        });
        window.addEventListener('submit', e => {
            if (!e.defaultPrevented && !e.target.target) begin(null);
        });
    }
})();

for (const link of document.querySelectorAll('.ts-bottom-nav a, .ts-navbar a.nav-link')) {
    if (link.pathname === location.pathname && !link.hash) link.setAttribute('aria-current', 'page');
}
