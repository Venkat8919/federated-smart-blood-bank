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
 * Returns true when a DRF paginated payload indicates more rows remain on subsequent pages.
 */
export function isTruncatedListResponse(data) {
  return Boolean(data && typeof data === 'object' && Array.isArray(data.results) && data.next);
}

/**
 * Normalizes a DRF `next` pagination URL into a relative path under the configured
 * apiClient baseURL so page traversal stays on the same API origin and never leaks
 * JWT headers or causes CORS/double-prefix issues.
 */
export function normalizeNextPageUrl(nextUrl, configuredBaseURL = baseURL) {
  if (!nextUrl || typeof nextUrl !== 'string') return null;

  const fallbackOrigin =
    typeof window !== 'undefined' && window.location?.origin
      ? window.location.origin
      : 'http://localhost';

  const baseParsed = new URL(configuredBaseURL, fallbackOrigin);
  const basePath = baseParsed.pathname.replace(/\/+$/, '');
  const nextParsed = new URL(nextUrl, baseParsed.origin);

  const isAbsoluteInput = /^https?:\/\//i.test(nextUrl);
  if (
    isAbsoluteInput &&
    nextParsed.origin !== baseParsed.origin &&
    nextParsed.origin !== fallbackOrigin &&
    !(basePath && nextParsed.pathname.startsWith(`${basePath}/`))
  ) {
    throw new Error('Unexpected cross-origin pagination link received from API.');
  }

  let relPath = nextParsed.pathname;
  if (basePath && (relPath === basePath || relPath.startsWith(`${basePath}/`))) {
    relPath = relPath.slice(basePath.length) || '/';
  }
  if (!relPath.startsWith('/')) {
    relPath = `/${relPath}`;
  }
  return `${relPath}${nextParsed.search}`;
}

/**
 * Normalizes a DRF paginated or unpaginated list response to a plain array.
 * Warns loudly if a paginated response still has `next` (use fetchAllPages instead).
 */
export function unwrapList(data) {
  if (Array.isArray(data)) return data;
  if (Array.isArray(data?.results)) {
    if (data.next) {
      console.warn(
        `unwrapList() received a truncated paginated response (count=${data.count ?? 'unknown'}, showing ${data.results.length}). Use fetchAllPages() to retrieve all pages.`
      );
    }
    return data.results;
  }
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

/**
 * Fetches every page of a DRF PageNumberPagination list endpoint (or plain array)
 * without silently truncating at PAGE_SIZE=25. Respects explicit `params.page`
 * when callers intentionally request a single page.
 */
export async function fetchAllPages(
  endpoint,
  { params = {}, maxPages = 100 } = {},
  fallbackErrorMessage = 'Failed to load complete list from server.'
) {
  const firstPageData = await apiRequest(
    () => apiClient.get(endpoint, { params }),
    fallbackErrorMessage
  );

  if (Array.isArray(firstPageData)) {
    return firstPageData;
  }
  if (!Array.isArray(firstPageData?.results)) {
    return [];
  }

  // If caller explicitly asked for a single page, return only that page.
  if (params && params.page !== undefined && params.page !== null && params.page !== '') {
    return firstPageData.results;
  }

  const allItems = [...firstPageData.results];
  let nextUrl = firstPageData.next || null;
  let pagesFetched = 1;
  const seenUrls = new Set();

  while (nextUrl) {
    if (pagesFetched >= maxPages) {
      throw new Error(
        `Pagination limit (${maxPages} pages) reached while loading ${endpoint}; refusing to silently truncate results.`
      );
    }
    const relNext = normalizeNextPageUrl(nextUrl, apiClient.defaults.baseURL || baseURL);
    if (!relNext || seenUrls.has(relNext)) {
      break;
    }
    seenUrls.add(relNext);

    const nextPageData = await apiRequest(
      () => apiClient.get(relNext),
      fallbackErrorMessage
    );
    if (Array.isArray(nextPageData?.results)) {
      allItems.push(...nextPageData.results);
    } else if (Array.isArray(nextPageData)) {
      allItems.push(...nextPageData);
      break;
    }
    nextUrl = nextPageData?.next || null;
    pagesFetched += 1;
  }

  return allItems;
}
