import { apiClient, safeApiCall } from "./client";
import { mockSystemAlerts } from "./fixtures";

export const getNotifications = async (params = {}) => {
  return safeApiCall(
    () => apiClient.get("/notifications/", { params }),
    mockSystemAlerts
  );
};

export const markNotificationRead = async (id) => {
  return safeApiCall(
    () => apiClient.post(`/notifications/${id}/mark-read/`),
    { success: true, id }
  );
};

export const resolveNotification = async (id) => {
  return safeApiCall(
    () => apiClient.post(`/notifications/${id}/resolve/`),
    { success: true, id, is_resolved: true }
  );
};
