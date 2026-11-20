/**
 * Axios HTTP Client with JWT interceptors, auto token refresh, and network fallback.
 */

import axios from 'axios';

const baseURL = import.meta.env.VITE_API_URL || '/api/v1';

export const apiClient = axios.create({
  baseURL,
  headers: {
    'Content-Type': 'application/json',
  },
  timeout: 10000,
});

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

// Response Interceptor: Refresh Token on 401 Unauthorized
apiClient.interceptors.response.use(
  (response) => response,
  async (error) => {
    const originalRequest = error.config;
    if (error.response?.status === 401 && !originalRequest._retry) {
      originalRequest._retry = true;
      const refreshToken = localStorage.getItem('refresh_token');
      if (refreshToken) {
        try {
          const res = await axios.post(`${baseURL}/auth/token/refresh/`, {
            refresh: refreshToken,
          });
          const newAccess = res.data.access;
          localStorage.setItem('access_token', newAccess);
          originalRequest.headers.Authorization = `Bearer ${newAccess}`;
          return apiClient(originalRequest);
        } catch (refreshErr) {
          localStorage.removeItem('access_token');
          localStorage.removeItem('refresh_token');
          localStorage.removeItem('user_profile');
          window.dispatchEvent(new Event('auth:logout'));
        }
      }
    }
    return Promise.reject(error);
  }
);

/**
 * Robust wrapper that attempts live backend call and cleanly falls back
 * to realistic development fixtures if the backend server is unreachable.
 */
export async function safeApiCall(apiCallOrPromise, fallbackData) {
  try {
    const promise = typeof apiCallOrPromise === 'function' ? apiCallOrPromise() : apiCallOrPromise;
    const response = await promise;
    return response.data !== undefined ? response.data : response;
  } catch (err) {
    if (!err.response || err.response.status >= 500 || err.code === 'ERR_NETWORK') {
      console.warn('Backend server unavailable or network error. Using high-fidelity development fixtures.', err.message);
      return fallbackData;
    }
    throw err;
  }
}
