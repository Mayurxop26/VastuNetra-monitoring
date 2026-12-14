import axios from "axios";

export const ACCESS_KEY = "vn_access_token";
const REFRESH_KEY = "vn_refresh_token";

export const tokenStore = {
  getAccess: () => localStorage.getItem(ACCESS_KEY),
  getRefresh: () => localStorage.getItem(REFRESH_KEY),
  set({ access_token, refresh_token }) {
    if (access_token) localStorage.setItem(ACCESS_KEY, access_token);
    if (refresh_token) localStorage.setItem(REFRESH_KEY, refresh_token);
  },
  clear() {
    localStorage.removeItem(ACCESS_KEY);
    localStorage.removeItem(REFRESH_KEY);
  },
};

const api = axios.create({ baseURL: import.meta.env.VITE_API_BASE_URL || "/api" });

api.interceptors.request.use((config) => {
  const token = tokenStore.getAccess();
  if (token && !config.headers.Authorization) config.headers.Authorization = `Bearer ${token}`;
  return config;
});

// One shared refresh request, so parallel 401s don't trigger several refreshes.
let refreshPromise = null;

async function refreshAccessToken() {
  const refresh = tokenStore.getRefresh();
  if (!refresh) throw new Error("No refresh token");
  const { data } = await axios.post(
    `${api.defaults.baseURL}/auth/refresh`,
    null,
    { headers: { Authorization: `Bearer ${refresh}` } }
  );
  tokenStore.set(data);
  return data.access_token;
}

api.interceptors.response.use(
  (response) => response,
  async (error) => {
    const original = error.config;
    const code = error.response?.data?.error?.code;
    if (error.response?.status === 401 && code === "TOKEN_EXPIRED" && !original._retried) {
      original._retried = true;
      try {
        refreshPromise = refreshPromise || refreshAccessToken();
        const token = await refreshPromise;
        original.headers.Authorization = `Bearer ${token}`;
        return api(original);
      } catch {
        tokenStore.clear();
        window.dispatchEvent(new Event("vn:logout"));
      } finally {
        refreshPromise = null;
      }
    } else if (error.response?.status === 401 && ["TOKEN_REVOKED", "ACCOUNT_UNAVAILABLE"].includes(code)) {
      tokenStore.clear();
      window.dispatchEvent(new Event("vn:logout"));
    }
    return Promise.reject(error);
  }
);

/** Readable message from the backend's {"error": {...}} format. */
export function errorMessage(error, fallback = "Something went wrong. Please try again.") {
  return error?.response?.data?.error?.message || (error?.request && !error.response
    ? "Cannot reach the server. Is the backend running?" : fallback);
}

/** Field-level validation messages, e.g. { email: ["Not a valid email."] }. */
export function errorDetails(error) {
  return error?.response?.data?.error?.details || {};
}

export default api;
