// The brand stylesheet switches on data-theme, so mirror the device setting onto it.
const prefersDark = window.matchMedia("(prefers-color-scheme: dark)");

function apply() {
  document.documentElement.dataset.theme = prefersDark.matches ? "dark" : "light";
}

apply();
prefersDark.addEventListener("change", apply);
