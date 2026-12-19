import { useAuth } from "../context/AuthContext";

const OPTIONS = [
  { value: "light", label: "Light" },
  { value: "dark", label: "Dark" },
  { value: "system", label: "Auto" },
];

/**
 * Light / dark / follow the computer. Three small buttons, one pressed; saved on the account.
 * `simple` (Workers): one big button that flips between light and dark.
 */
export default function ThemeSwitch({ simple = false }) {
  const { theme, setTheme } = useAuth();
  if (simple) {
    const dark = document.documentElement.dataset.theme === "dark";
    return (
      <button type="button" className="btn btn-light btn-sm" onClick={() => setTheme(dark ? "light" : "dark")}>
        {dark ? "Light mode" : "Dark mode"}
      </button>
    );
  }
  return (
    <div className="theme-switch" role="group" aria-label="Colour theme">
      {OPTIONS.map((o) => (
        <button key={o.value} type="button" aria-pressed={theme === o.value} onClick={() => setTheme(o.value)}
                title={o.value === "system" ? "Follow the computer's setting" : `${o.label} mode`}>
          {o.label}
        </button>
      ))}
    </div>
  );
}
