import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { authApi } from "../api";
import { ACCESS_KEY, tokenStore } from "../api/client";
import { applyTheme, storedTheme } from "../utils/theme";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(Boolean(tokenStore.getAccess()));

  // Restore the session on page load.
  useEffect(() => {
    if (!tokenStore.getAccess()) return;
    authApi
      .me()
      .then(setUser)
      .catch(() => tokenStore.clear())
      .finally(() => setLoading(false));
  }, []);

  // The API client fires this when tokens can no longer be refreshed.
  useEffect(() => {
    const onLogout = () => setUser(null);
    window.addEventListener("vn:logout", onLogout);
    return () => window.removeEventListener("vn:logout", onLogout);
  }, []);

  // Tokens live in localStorage, which every tab shares. When another tab logs in
  // (maybe as a different role) or logs out, follow it, so this tab never shows one
  // user while sending another user's token.
  useEffect(() => {
    const onStorage = (event) => {
      if (event.key !== ACCESS_KEY && event.key !== null) return;
      if (!tokenStore.getAccess()) {
        setUser(null);
        return;
      }
      authApi.me().then(setUser).catch(() => setUser(null));
    };
    window.addEventListener("storage", onStorage);
    return () => window.removeEventListener("storage", onStorage);
  }, []);

  const login = useCallback(async (email, password) => {
    const data = await authApi.login(email, password);
    tokenStore.set(data);
    setUser(data.user);
    return data.user;
  }, []);

  // The account's colour theme wins over this device's last choice once someone is logged in.
  useEffect(() => {
    if (user?.theme) applyTheme(user.theme);
  }, [user?.theme]);

  /** Switch at once, then save on the account; if saving fails the device still keeps the choice. */
  const setTheme = useCallback(async (theme) => {
    applyTheme(theme);
    setUser((u) => (u ? { ...u, theme } : u));
    try {
      const saved = await authApi.setPreferences({ theme });
      setUser(saved);
    } catch {
      /* offline or old backend: the choice stays on this device */
    }
  }, []);

  const logout = useCallback(async () => {
    try {
      await authApi.logout();
    } catch {
      /* token may already be invalid; log out locally anyway */
    }
    tokenStore.clear();
    setUser(null);
  }, []);

  const value = useMemo(
    () => ({ user, loading, login, logout, setTheme, theme: user?.theme || storedTheme() }),
    [user, loading, login, logout, setTheme],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside <AuthProvider>");
  return ctx;
}

export { AuthContext };
