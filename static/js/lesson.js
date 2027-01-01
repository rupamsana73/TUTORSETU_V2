(() => {
    "use strict";
    const canvas = document.querySelector("#sine-demo");
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    const controls = document.querySelector(".lesson-controls");
    const button = controls.querySelector("button");
    const slider = controls.querySelector("input");
    const degrees = document.querySelector("#degrees");
    const output = document.querySelector("#sine-value");
    const motion = matchMedia("(prefers-reduced-motion: reduce)");
    const tau = 2 * Math.PI;
    const cx = 106, cy = 113, radius = 82, start = 238, span = 330;
    const amber = "#ffca63", mint = "#83efcd", axis = "#b5dbcd96";
    let angle = Number(slider.value);
    let playing = !motion.matches, visible = true, frame, previous;

    function path(points, color, width = 1.5) {
        ctx.beginPath();
        for (const [x, y] of points) ctx.lineTo(x, y);
        ctx.strokeStyle = color;
        ctx.lineWidth = width;
        ctx.stroke();
    }

    function circle(x, y, r, color, fill = true) {
        ctx.beginPath();
        ctx.arc(x, y, r, 0, tau);
        if (fill) {
            ctx.fillStyle = color;
            ctx.fill();
        } else {
            ctx.lineWidth = 3;
            ctx.strokeStyle = color;
            ctx.stroke();
        }
    }

    const wave = [];
    for (let i = 0; i <= 180; i++) {
        wave.push([start + span * i/180, cy - radius * Math.sin(tau*i/180)]);
    }

    function paint() {
        const theta = angle * tau / 360;
        const px = cx + radius * Math.cos(theta);
        const py = cy - radius * Math.sin(theta);
        const gx = start + span * angle / 360;
        ctx.clearRect(0, 0, 600, 242);
        ctx.lineCap = "round";
        ctx.lineJoin = "round";
        path([[6,cy],[589,cy]], axis);
        path([[581,cy-5],[589,cy],[581,cy+5]], axis);
        path([[cx,13],[cx,213]], axis);
        path([[start,13],[start,213]], axis);
        circle(cx,cy,radius,mint,false);
        ctx.fillStyle = "#deeee6";
        ctx.font = canvas.clientWidth < 430 ? "25px Georgia" : "19px Georgia";
        ctx.textAlign = "center";
        [0,90,180,270,360].forEach((deg, i) => {
            const x = start + span * i / 4;
            path([[x,cy-5],[x,cy+5]], axis);
            ctx.fillText(deg + "°", x, 233);
        });
        ctx.fillText("1", start-16, cy-radius+5);
        ctx.fillText("−1", start-18, cy+radius+5);
        path(wave, "#a3edd997", 3);
        path([...wave.slice(0, Math.floor(angle/2)+1), [gx,py]], mint, 5);
        ctx.setLineDash([5,7]);
        path([[px,py],[gx,py]], "#ffe1a3", 2);
        ctx.setLineDash([]);
        path([[cx,cy],[px,py]], "#fff6d8", 3);
        path([[gx,cy],[gx,py]], amber, 3);
        circle(cx,cy,4,"#fff6d8");
        for (const x of [px,gx]) {
            circle(x,py,15,"#ffcb6540");
            circle(x,py,7,amber);
        }
        const rounded = Math.round(angle);
        slider.value = rounded;
        degrees.textContent = rounded;
        const value = Math.sin(rounded * tau / 360);
        output.textContent = (Math.abs(value) < 0.005 ? 0 : value).toFixed(2);
    }

    function resize() {
        const scale = Math.max(1, canvas.clientWidth * Math.min(devicePixelRatio, 3) / 600);
        canvas.width = Math.round(600 * scale);
        canvas.height = Math.round(242 * scale);
        ctx.setTransform(scale,0,0,scale,0,0);
        paint();
    }

    function tick(now) {
        if (previous !== undefined) angle = (angle + Math.min(now - previous, 100) * 0.025) % 360;
        previous = now;
        paint();
        frame = requestAnimationFrame(tick);
    }

    function sync() {
        cancelAnimationFrame(frame);
        previous = undefined;
        button.setAttribute("aria-label", playing ? "Pause animation" : "Play animation");
        button.firstElementChild.className = playing ? "bi bi-pause-fill" : "bi bi-play-fill";
        if (playing && visible && !document.hidden) frame = requestAnimationFrame(tick);
    }

    button.addEventListener("click", () => { playing = !playing; sync(); });
    slider.addEventListener("input", () => {
        playing = false;
        angle = Number(slider.value);
        sync();
        paint();
    });
    document.addEventListener("visibilitychange", sync);
    motion.addEventListener("change", () => { playing = !motion.matches; sync(); });
    window.addEventListener("resize", resize);
    if ("IntersectionObserver" in window) {
        new IntersectionObserver(([entry]) => {
            visible = entry.isIntersecting;
            sync();
        }).observe(canvas);
    }
    const steps = document.querySelector(".angle-steps");
    if (steps) {
        steps.hidden = false;
        steps.addEventListener("click", event => {
            const step = event.target.closest("[data-angle]");
            if (!step) return;
            slider.value = step.dataset.angle;
            slider.dispatchEvent(new Event("input"));
        });
    }
    controls.hidden = false;
    resize();
    sync();
})();
