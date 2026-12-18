/**
 * System Alerts & Notifications API (backed strictly by /api/v1/alerts/).
 * Zero mock fallbacks; errors propagate cleanly to the UI.
 */

import { apiClient, apiRequest, unwrapList } from './client';

export const getNotifications = async (params = {}) => {
  const data = await apiRequest(
    () => apiClient.get('/alerts/', { params }),
    'Failed to load system alerts.'
  );
  return unwrapList(data);
};

export const resolveNotification = async (id) => {
  return apiRequest(
    () => apiClient.post(`/alerts/${id}/resolve/`),
    'Failed to resolve system alert.'
  );
};

export const getUserNotifications = async (params = {}) => {
  const data = await apiRequest(
    () => apiClient.get('/user-notifications/', { params }),
    'Failed to load personal notifications.'
  );
  return unwrapList(data);
};

export const getNotificationChannelStatus = async () => {
  return apiRequest(
    () => apiClient.get('/user-notifications/channel-status/'),
    'Failed to load notification channel status.'
  );
};

export const markUserNotificationRead = async (id) => {
  return apiRequest(
    () => apiClient.post(`/user-notifications/${id}/read/`),
    'Failed to mark notification as read.'
  );
};

export const markAllUserNotificationsRead = async () => {
  return apiRequest(
    () => apiClient.post('/user-notifications/mark-all-read/'),
    'Failed to mark all notifications as read.'
  );
};

export const notificationsApi = {
  getNotifications,
  resolveNotification,
};
