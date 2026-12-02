import axios from "axios";

const API_BASE = (import.meta.env.VITE_API_URL || "").replace(/\/+$/, "");

export const api = axios.create({
  baseURL: API_BASE,
  timeout: 15000,
  headers: {
    "Content-Type": "application/json",
  },
});

api.interceptors.request.use((config) => {
  const token = localStorage.getItem("cp_access_token");
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

api.interceptors.response.use(
  (response) => response,
  async (error) => {
    const original = error.config;
    if (error.response?.status === 401 && !original._retry) {
      original._retry = true;
      const refresh = localStorage.getItem("cp_refresh_token");
      if (refresh) {
        try {
          const res = await axios.post(`${API_BASE}/api/auth/refresh`, { refresh_token: refresh });
          localStorage.setItem("cp_access_token", res.data.access_token);
          localStorage.setItem("cp_refresh_token", res.data.refresh_token);
          original.headers.Authorization = `Bearer ${res.data.access_token}`;
          return api(original);
        } catch {
          localStorage.removeItem("cp_access_token");
          localStorage.removeItem("cp_refresh_token");
        }
      }
    }
    return Promise.reject(error);
  }
);

export function downloadBlob(url, filename) {
  return api.get(url, { responseType: "blob" }).then((res) => {
    const blobUrl = window.URL.createObjectURL(new Blob([res.data]));
    const a = document.createElement("a");
    a.href = blobUrl;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    window.URL.revokeObjectURL(blobUrl);
  });
}
