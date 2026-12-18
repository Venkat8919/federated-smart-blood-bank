/**
 * Axios HTTP Client with JWT interceptors, rotated refresh-token persistence,
 * and strict fail-loud error handling (no fake-success mock fallbacks).
 */

import axios from 'axios';

const baseURL = import.meta.env.VITE_API_URL || import.meta.env.VITE_API_BASE_URL || '/api/v1';

export const apiClient = axios.create({
  baseURL,
  headers: {
    'Content-Type': 'application/json',
  },
  timeout: 15000,
});

// Single-flight refresh guard so concurrent 401s share one refresh call
let refreshPromise = null;

// Request Interceptor: Attach JWT Access Token
apiClient.interceptors.request.use(
  (config) => {
    const token = localStorage.getItem('access_token');
    if (token) {
      config.headers.Authorization = `Bearer ${token}`;
    }
    return config;
  },
  (error) => Promise.reject(error)
);

// Response Interceptor: Refresh Token on 401 Unauthorized (preserving rotated refresh token)
apiClient.interceptors.response.use(
  (response) => response,
  async (error) => {
    const originalRequest = error.config || {};
    const requestUrl = originalRequest.url || '';
    const isAuthEndpoint =
      requestUrl.includes('/auth/login/') ||
      requestUrl.includes('/auth/register/') ||
      requestUrl.includes('/auth/token/refresh/') ||
      requestUrl.includes('/auth/password-reset');

    if (
      error.response?.status === 401 &&
      !originalRequest._retry &&
      !isAuthEndpoint
    ) {
      originalRequest._retry = true;
      const refreshToken = localStorage.getItem('refresh_token');
      if (refreshToken) {
        try {
          if (!refreshPromise) {
            refreshPromise = axios
              .post(`${baseURL}/auth/token/refresh/`, { refresh: refreshToken })
              .finally(() => {
                refreshPromise = null;
              });
          }
          const res = await refreshPromise;
          const newAccess = res.data?.access;
          const newRefresh = res.data?.refresh;
          if (!newAccess) {
            throw new Error('Refresh response did not include an access token.');
          }
          localStorage.setItem('access_token', newAccess);
          // Persist rotated refresh token (SIMPLE_JWT ROTATE_REFRESH_TOKENS=True)
          if (newRefresh) {
            localStorage.setItem('refresh_token', newRefresh);
          }
          originalRequest.headers = originalRequest.headers || {};
          originalRequest.headers.Authorization = `Bearer ${newAccess}`;
          return apiClient(originalRequest);
        } catch {
          localStorage.removeItem('access_token');
          localStorage.removeItem('refresh_token');
          localStorage.removeItem('user_profile');
          window.dispatchEvent(new Event('auth:logout'));
        }
      } else {
        localStorage.removeItem('access_token');
        localStorage.removeItem('user_profile');
        window.dispatchEvent(new Event('auth:logout'));
      }
    }
    return Promise.reject(error);
  }
);

/**
 * Extracts a concise, user-safe error message from DRF / Axios errors.
 */
export function extractApiError(err, fallbackMessage = 'Request failed. Please try again.') {
  const data = err?.response?.data;
  if (typeof data === 'string' && data.trim()) {
    return data.length > 240 ? `${data.slice(0, 240)}...` : data;
  }
  if (data && typeof data === 'object') {
    if (typeof data.error === 'string' && data.error) return data.error;
    if (typeof data.detail === 'string' && data.detail) return data.detail;
    if (Array.isArray(data.non_field_errors) && data.non_field_errors.length > 0) {
      return data.non_field_errors.join(' ');
    }
    const fieldMessages = Object.entries(data)
      .filter(([key]) => key !== 'status')
      .map(([field, val]) => {
        const text = Array.isArray(val) ? val.join(' ') : String(val);
        return `${field}: ${text}`;
      });
    if (fieldMessages.length > 0) {
      return fieldMessages.join(' | ');
    }
  }
  if (err?.code === 'ERR_NETWORK' || !err?.response) {
    return 'Unable to reach the backend API server. Verify Django is running and retry.';
  }
  return err?.message || fallbackMessage;
}

/**
 * Normalizes a DRF paginated or unpaginated list response to a plain array.
 */
export function unwrapList(data) {
  if (Array.isArray(data)) return data;
  if (Array.isArray(data?.results)) return data.results;
  return [];
}

/**
 * Executes a real backend API call and throws an annotated Error on failure.
 * Never fabricates success payloads or silently substitutes mock data.
 */
export async function apiRequest(apiCallFn, fallbackErrorMessage) {
  try {
    const response = await apiCallFn();
    return response.data !== undefined ? response.data : response;
  } catch (err) {
    const enriched = new Error(extractApiError(err, fallbackErrorMessage));
    enriched.status = err?.response?.status;
    enriched.response = err?.response;
    enriched.cause = err;
    throw enriched;
  }
}
