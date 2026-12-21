// ---------------------------------------------------------------- navigation
const toggle = document.querySelector(".nav-toggle");
const nav = document.getElementById("site-nav");

toggle?.addEventListener("click", () => {
    const open = nav.classList.toggle("open");
    toggle.setAttribute("aria-expanded", String(open));
});

// --------------------------------------------------------------- light / dark
const root = document.documentElement;
const themeButton = document.querySelector(".theme-toggle");

function setTheme(theme) {
    root.dataset.theme = theme;
    try { localStorage.setItem("theme", theme); } catch (e) { /* private mode */ }
    themeButton?.setAttribute("aria-pressed", String(theme === "dark"));
    document.dispatchEvent(new CustomEvent("themechange"));
}

themeButton?.setAttribute("aria-pressed", String(root.dataset.theme === "dark"));
themeButton?.addEventListener("click", () => setTheme(root.dataset.theme === "dark" ? "light" : "dark"));

// ------------------------------------------------------------------ lightbox
const box = document.querySelector(".lightbox");
if (box && box.showModal) {
    const boxImg = box.querySelector("img");
    const boxCap = box.querySelector("p");
    document.querySelectorAll(".zoom").forEach((btn) => {
        btn.addEventListener("click", () => {
            const img = btn.querySelector("img");
            boxImg.src = img.src;
            boxImg.alt = img.alt;
            boxCap.textContent = img.alt;
            box.showModal();
        });
    });
    box.querySelector(".lightbox-close").addEventListener("click", () => box.close());
    box.addEventListener("click", (e) => { if (e.target === box) box.close(); });
}

// ------------------------------------------------- tractography-style canvas
// Particles drift through a smooth vector field and leave fading trails, coloured
// like a diffusion-MRI direction map: red = left/right, green = up/down, blue = "depth".
const reduceMotion = matchMedia("(prefers-reduced-motion: reduce)").matches;

function parseRGB(str) {
    const m = str.match(/\d+(\.\d+)?/g) || [0, 0, 0];
    return m.slice(0, 3).map(Number);
}

function tracts(canvas) {
    const ctx = canvas.getContext("2d");
    const hero = canvas.classList.contains("tracts--hero");
    let w = 0, h = 0, dpr = 1, particles = [], bg = [244, 241, 234], dark = false;
    let running = false, visible = true, t = Math.random() * 100;
    const pointer = { x: -1e4, y: -1e4 };

    function readTheme() {
        bg = parseRGB(getComputedStyle(document.body).backgroundColor);
        dark = root.dataset.theme === "dark";
    }

    function spawn(p) {
        p.x = Math.random() * w;
        p.y = Math.random() * h;
        p.life = 160 + Math.random() * 320;
        return p;
    }

    function resize() {
        const r = canvas.getBoundingClientRect();
        dpr = Math.min(window.devicePixelRatio || 1, 2);
        w = Math.max(1, r.width); h = Math.max(1, r.height);
        canvas.width = w * dpr; canvas.height = h * dpr;
        ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
        const n = Math.round((w * h) / (hero ? 2600 : 3000));
        particles = Array.from({ length: Math.min(n, hero ? 900 : 420) }, () => spawn({}));
        clear();
    }

    function clear() {
        ctx.fillStyle = `rgb(${bg.join(",")})`;
        ctx.fillRect(0, 0, w, h);
    }

    // angle of the field: long arcing bundles, a bit like the corpus callosum
    function field(x, y) {
        const nx = x / w - 0.5, ny = y / h - 0.5;
        let a = Math.sin(nx * 3.2 + t * 0.12) * 1.1
            + Math.cos(ny * 4.1 - t * 0.09) * 0.8
            + Math.atan2(ny, nx + 0.0001) * 0.35;
        const dx = x - pointer.x, dy = y - pointer.y, d2 = dx * dx + dy * dy;
        if (d2 < 22000) a += (1 - d2 / 22000) * 1.6; // swirl around the cursor
        return a;
    }

    function step() {
        ctx.fillStyle = `rgba(${bg.join(",")},${dark ? 0.022 : 0.02})`;
        ctx.fillRect(0, 0, w, h);
        ctx.lineWidth = hero ? 1.25 : 1.1;
        ctx.lineCap = "round";
        const sat = dark ? 255 : 225, floor = dark ? 40 : 10;
        for (const p of particles) {
            const a = field(p.x, p.y);
            const vx = Math.cos(a), vy = Math.sin(a);
            const vz = Math.sin(p.x * 0.004 + p.y * 0.003 + t * 0.2);
            const m = Math.hypot(vx, vy, vz) || 1;
            const r = floor + Math.abs(vx / m) * sat;
            const g = floor + Math.abs(vy / m) * sat;
            const b = floor + Math.abs(vz / m) * sat;
            const nx = p.x + vx * 2.1, ny = p.y + vy * 2.1;
            ctx.strokeStyle = `rgba(${r | 0},${g | 0},${b | 0},${dark ? 0.75 : 0.6})`;
            ctx.beginPath(); ctx.moveTo(p.x, p.y); ctx.lineTo(nx, ny); ctx.stroke();
            p.x = nx; p.y = ny;
            if (--p.life < 0 || nx < -5 || ny < -5 || nx > w + 5 || ny > h + 5) spawn(p);
        }
        t += 0.004;
    }

    function loop() {
        if (!running) return;
        step();
        requestAnimationFrame(loop);
    }

    function start() {
        if (running || reduceMotion || !visible || document.hidden) return;
        running = true;
        requestAnimationFrame(loop);
    }

    function stop() { running = false; }

    readTheme();
    resize();
    if (reduceMotion) { for (let i = 0; i < 260; i++) step(); }

    new ResizeObserver(() => { resize(); if (reduceMotion) for (let i = 0; i < 260; i++) step(); }).observe(canvas);
    new IntersectionObserver(([e]) => { visible = e.isIntersecting; visible ? start() : stop(); }).observe(canvas);
    document.addEventListener("visibilitychange", () => (document.hidden ? stop() : start()));
    document.addEventListener("themechange", () => {
        readTheme(); clear();
        if (reduceMotion) for (let i = 0; i < 260; i++) step();
    });
    canvas.parentElement.addEventListener("pointermove", (e) => {
        const r = canvas.getBoundingClientRect();
        pointer.x = e.clientX - r.left; pointer.y = e.clientY - r.top;
    });
    canvas.parentElement.addEventListener("pointerleave", () => { pointer.x = pointer.y = -1e4; });
    start();
}

document.querySelectorAll("canvas.tracts").forEach(tracts);
