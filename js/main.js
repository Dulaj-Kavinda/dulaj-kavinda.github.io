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
