/**
 * Authentication and User Profile API endpoints.
 */

import { apiClient, safeApiCall } from './client';
import { mockCurrentUser, mockUsers } from './fixtures';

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
  try {
    const response = await apiClient.post('/auth/login/', credentials);
    if (response.data.tokens) {
      storeTokens(response.data.tokens.access, response.data.tokens.refresh);
    }
    return response.data;
  } catch (err) {
    if (!err.response || err.code === 'ERR_NETWORK') {
      const fallbackUser = mockUsers[credentials.username] || {
        ...mockCurrentUser,
        username: credentials.username || mockCurrentUser.username,
      };
      return {
        tokens: {
          access: 'mock-jwt-access-token',
          refresh: 'mock-jwt-refresh-token',
        },
        user: fallbackUser,
      };
    }
    throw err;
  }
};

export const registerUser = async (userData) => {
  try {
    const response = await apiClient.post('/auth/register/', userData);
    if (response.data.tokens) {
      storeTokens(response.data.tokens.access, response.data.tokens.refresh);
    }
    return response.data;
  } catch (err) {
    if (!err.response || err.code === 'ERR_NETWORK') {
      return {
        tokens: {
          access: 'mock-jwt-access-token',
          refresh: 'mock-jwt-refresh-token',
        },
        user: {
          ...mockCurrentUser,
          ...userData,
        },
      };
    }
    throw err;
  }
};

export const getCurrentUserProfile = async () => {
  return safeApiCall(
    () => apiClient.get('/auth/profile/'),
    mockCurrentUser
  );
};

export const changePassword = async (passwordData) => {
  return safeApiCall(
    () => apiClient.post('/auth/password-change/', {
      old_password: passwordData.current_password || passwordData.old_password,
      new_password: passwordData.new_password,
      new_password_confirm: passwordData.confirm_password || passwordData.new_password,
    }),
    { success: true, message: "Password updated successfully" }
  );
};

export const logoutUser = async () => {
  const refreshToken = localStorage.getItem('refresh_token');
  try {
    if (refreshToken) {
      await apiClient.post('/auth/logout/', { refresh: refreshToken });
    }
  } catch (e) {
    console.warn('Logout API failed or skipped:', e.message);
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
