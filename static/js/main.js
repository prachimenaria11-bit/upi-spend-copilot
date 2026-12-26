// 1. Login photo moves slightly with the mouse (off if the user prefers less motion).
const hero = document.querySelector(".hero");
if (hero && !matchMedia("(prefers-reduced-motion: reduce)").matches) {
  hero.addEventListener("pointermove", (e) => {
    hero.style.setProperty("--x", 45 + (e.clientX / innerWidth) * 10 + "%");
    hero.style.setProperty("--y", 45 + (e.clientY / innerHeight) * 10 + "%");
  });
}
// 2. Light and dark theme, remembered in this browser.
const root = document.documentElement;
root.dataset.theme = localStorage.getItem("theme") || "light";
document.getElementById("theme")?.addEventListener("click", () => {
  root.dataset.theme = root.dataset.theme === "dark" ? "light" : "dark";
  localStorage.setItem("theme", root.dataset.theme);
});
