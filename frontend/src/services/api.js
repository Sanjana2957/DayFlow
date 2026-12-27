import axios from 'axios';

const RAW_BASE_URL = import.meta.env.VITE_API_BASE_URL || (import.meta.env.DEV ? 'http://localhost:8000' : '');
if (!RAW_BASE_URL && typeof console !== 'undefined') {
  console.error('VITE_API_BASE_URL is not configured. Set it to your deployed backend URL.');
}
export const API_BASE_URL = RAW_BASE_URL.trim().replace(/\/+$/, '').replace(/\/api$/i, '');
export const TOKEN_STORAGE_KEY = 'planner_access_token';

const api = axios.create({
  baseURL: API_BASE_URL,
  timeout: 60000,
  headers: {
    'Content-Type': 'application/json',
  },
});

let unauthorizedHandler = null;

export function setUnauthorizedHandler(handler) {
  unauthorizedHandler = handler;
}

export function getStoredToken() {
  try {
    return window.sessionStorage.getItem(TOKEN_STORAGE_KEY);
  } catch {
    return null;
  }
}

export function setStoredToken(token) {
  try {
    if (token) {
      window.sessionStorage.setItem(TOKEN_STORAGE_KEY, token);
    } else {
      window.sessionStorage.removeItem(TOKEN_STORAGE_KEY);
    }
  } catch {
    // Ignore storage quota/privacy restrictions
  }
}

export function clearStoredToken() {
  setStoredToken(null);
}

api.interceptors.request.use(
  (config) => {
    const token = getStoredToken();
    if (token) {
      config.headers.Authorization = `Bearer ${token}`;
    }
    return config;
  },
  (error) => Promise.reject(error)
);

api.interceptors.response.use(
  (response) => response,
  (error) => {
    const status = error?.response?.status;
    const url = error?.config?.url || '';
    const isAuthAttempt =
      url.includes('/api/auth/login') || url.includes('/api/auth/register');

    if (status === 401 && !isAuthAttempt && typeof unauthorizedHandler === 'function') {
      unauthorizedHandler();
    }
    return Promise.reject(error);
  }
);

export function extractApiError(error, fallbackMessage = 'Something went wrong. Please try again.') {
  if (!error) return fallbackMessage;

  if (error.code === 'ECONNABORTED') {
    return 'Request timed out. Please verify the backend server is running.';
  }

  if (!error.response) {
    return 'Unable to reach the server. Please check that the backend API is running.';
  }

  const data = error.response.data;
  if (data?.details?.errors?.length) {
    return data.details.errors
      .map((err) => err.message)
      .filter(Boolean)
      .join(' ');
  }

  if (typeof data?.message === 'string' && data.message.trim()) {
    return data.message;
  }

  if (typeof data?.detail === 'string' && data.detail.trim()) {
    return data.detail;
  }

  return fallbackMessage;
}

export default api;
