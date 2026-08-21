const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || "http://localhost:8000/api";

function getToken() {
  return localStorage.getItem("didar_token");
}

export function setToken(token) {
  if (token) localStorage.setItem("didar_token", token);
  else localStorage.removeItem("didar_token");
}

async function request(path, { method = "GET", body, params } = {}) {
  let url = `${API_BASE_URL}${path}`;
  if (params) {
    const qs = new URLSearchParams(params).toString();
    if (qs) url += `?${qs}`;
  }
  const headers = { "Content-Type": "application/json" };
  const token = getToken();
  if (token) headers["Authorization"] = `Token ${token}`;

  const isFormData = body instanceof FormData;
  const res = await fetch(url, {
    method,
    headers: isFormData ? (token ? { Authorization: `Token ${token}` } : {}) : headers,
    body: body ? (isFormData ? body : JSON.stringify(body)) : undefined,
  });

  if (res.status === 204) return null;
  const data = await res.json().catch(() => null);
  if (!res.ok) {
    const message = data?.detail || JSON.stringify(data) || res.statusText;
    throw new Error(message);
  }
  return data;
}

export const api = {
  get: (path, params) => request(path, { method: "GET", params }),
  post: (path, body) => request(path, { method: "POST", body }),
  patch: (path, body) => request(path, { method: "PATCH", body }),
  del: (path) => request(path, { method: "DELETE" }),
};

export async function login(username, password) {
  const data = await request("/tenancy/auth/login/", { method: "POST", body: { username, password } });
  setToken(data.token);
  return data.user;
}

export async function fetchMe() {
  return request("/tenancy/auth/me/");
}

export function logout() {
  setToken(null);
}
