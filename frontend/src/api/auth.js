/**
 * Authentication and User Profile API endpoints.
 * Strictly communicates with Django REST APIs; no mock fallbacks.
 */

import { apiClient } from './client';

export const storeTokens = (access, refresh) => {
  if (access) localStorage.setItem('access_token', access);
  if (refresh) localStorage.setItem('refresh_token', refresh);
};

export const clearStoredTokens = () => {
  localStorage.removeItem('access_token');
  localStorage.removeItem('refresh_token');
  localStorage.removeItem('user_profile');
};

export const getStoredTokens = () => ({
  access: localStorage.getItem('access_token'),
  refresh: localStorage.getItem('refresh_token'),
});

export const loginUser = async (credentials) => {
  const response = await apiClient.post('/auth/login/', credentials);
  if (response.data?.tokens) {
    storeTokens(response.data.tokens.access, response.data.tokens.refresh);
  }
  return response.data;
};

export const registerUser = async (userData) => {
  const response = await apiClient.post('/auth/register/', userData);
  if (response.data?.tokens) {
    storeTokens(response.data.tokens.access, response.data.tokens.refresh);
  }
  return response.data;
};

export const getCurrentUserProfile = async () => {
  const response = await apiClient.get('/auth/profile/');
  return response.data;
};

export const changePassword = async (passwordData) => {
  const response = await apiClient.post('/auth/password-change/', {
    old_password: passwordData.current_password || passwordData.old_password,
    new_password: passwordData.new_password,
    new_password_confirm: passwordData.confirm_password || passwordData.new_password,
  });
  return response.data;
};

export const logoutUser = async () => {
  const refreshToken = localStorage.getItem('refresh_token');
  try {
    if (refreshToken) {
      await apiClient.post('/auth/logout/', { refresh: refreshToken });
    }
  } catch (e) {
    console.warn('Backend logout notification skipped or failed:', e?.message || e);
  } finally {
    clearStoredTokens();
  }
};

export const authApi = {
  login: loginUser,
  register: registerUser,
  getProfile: getCurrentUserProfile,
  logout: logoutUser,
  changePassword,
};
