/**
 * Administrative User, Role, Facility & Audit API.
 * Strictly governed by backend CanManageUser / IsSystemAdmin RBAC.
 */

import { apiClient, apiRequest, unwrapList } from './client';

export const getUsers = async () => {
  const data = await apiRequest(
    () => apiClient.get('/users/'),
    'Failed to load users.'
  );
  return unwrapList(data);
};

export const assignUserRole = async (userId, role, reason = '') => {
  return apiRequest(
    () => apiClient.post(`/users/${userId}/assign-role/`, { role, reason }),
    'Failed to assign user role.'
  );
};

export const associateUserFacility = async (userId, { blood_bank = null, hospital = null }) => {
  return apiRequest(
    () => apiClient.post(`/users/${userId}/associate-facility/`, { blood_bank, hospital }),
    'Failed to update facility association.'
  );
};

export const setUserActive = async (userId, is_active, reason = '') => {
  return apiRequest(
    () => apiClient.post(`/users/${userId}/set-active/`, { is_active, reason }),
    `Failed to ${is_active ? 'activate' : 'deactivate'} user account.`
  );
};

export const getUserRoleAudits = async () => {
  const data = await apiRequest(
    () => apiClient.get('/user-role-audits/'),
    'Failed to load role audit history.'
  );
  return unwrapList(data);
};
