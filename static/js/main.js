// 1. Login photo moves slightly with the mouse (off if the user prefers less motion).
const hero = document.querySelector(".hero");
if (hero && !matchMedia("(prefers-reduced-motion: reduce)").matches) {
  hero.addEventListener("pointermove", (e) => {
    hero.style.setProperty("--x", 40 + (e.clientX / innerWidth) * 20 + "%");
    hero.style.setProperty("--y", 40 + (e.clientY / innerHeight) * 20 + "%");
  });
}
// 2. Three themes plus dark mode, remembered in this browser.
const root = document.documentElement, pick = document.getElementById("palette");
function apply(theme, dark) {
  root.dataset.t = theme;
  if (dark && theme !== "midnight") root.dataset.d = "1"; else delete root.dataset.d;
  localStorage.setItem("theme", theme);
  localStorage.setItem("dark", dark ? "1" : "");
  if (pick) pick.value = theme;
}
apply(localStorage.getItem("theme") || "warm", localStorage.getItem("dark"));
// reload so the charts pick up the new text colour
pick?.addEventListener("change", () => { apply(pick.value, localStorage.getItem("dark")); location.reload(); });
document.getElementById("theme")?.addEventListener("click", () => {
  apply(localStorage.getItem("theme") || "warm", !localStorage.getItem("dark")); location.reload();
});
if (window.lucide) lucide.createIcons();
