// Light / dark mode. The choice is saved on the user's account (so the website and the app match) and in
// localStorage (so the login page and the first paint already use it). "system" follows the computer/phone.
export const THEMES = ["system", "light", "dark"];
export const THEME_KEY = "vn_theme";

const media = () => (typeof window !== "undefined" && window.matchMedia ? window.matchMedia("(prefers-color-scheme: dark)") : null);

export function storedTheme() {
  try {
    const t = localStorage.getItem(THEME_KEY);
    return THEMES.includes(t) ? t : "system";
  } catch {
    return "system";
  }
}

export function resolveTheme(pref) {
  if (pref === "light" || pref === "dark") return pref;
  return media()?.matches ? "dark" : "light";
}

let current = "system";
let listening = false;

function paint() {
  document.documentElement.dataset.theme = resolveTheme(current);
}

/** Apply a preference now and remember it on this device. */
export function applyTheme(pref) {
  current = THEMES.includes(pref) ? pref : "system";
  try {
    localStorage.setItem(THEME_KEY, current);
  } catch {
    /* private mode: still apply */
  }
  paint();
  const m = media();
  if (m && !listening) {
    // follow the computer when it switches between day and night, while "system" is chosen
    m.addEventListener?.("change", () => current === "system" && paint());
    listening = true;
  }
}
