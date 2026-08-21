// Dark-mode toggle for ShopMock v2 — persisted in localStorage.
(function () {
  const KEY = "shopmock-v2-theme";
  const html = document.documentElement;

  function apply(theme) {
    html.setAttribute("data-bs-theme", theme);
    const btn = document.querySelector('[data-testid="theme-toggle-btn"]');
    if (btn) {
      btn.setAttribute("data-theme", theme);
      btn.textContent = theme === "dark" ? "Light mode" : "Dark mode";
    }
  }

  const saved = localStorage.getItem(KEY) || "light";
  apply(saved);

  document.addEventListener("DOMContentLoaded", function () {
    apply(localStorage.getItem(KEY) || "light");
    const btn = document.querySelector('[data-testid="theme-toggle-btn"]');
    if (!btn) return;
    btn.addEventListener("click", function () {
      const current = localStorage.getItem(KEY) || "light";
      const next = current === "dark" ? "light" : "dark";
      localStorage.setItem(KEY, next);
      apply(next);
    });
  });
})();
