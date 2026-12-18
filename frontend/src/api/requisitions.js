/**
 * Blood Requisitions and Item Allocations API.
 * Strictly passes RequisitionItem UUID (never BloodRequisition UUID) to allocate_unit.
 * Zero mock fallbacks; errors propagate cleanly.
 */

import { apiClient, apiRequest, unwrapList } from './client';

export const getRequisitions = async (filters = {}) => {
  const data = await apiRequest(
    () => apiClient.get('/requisitions/', { params: filters }),
    'Failed to load blood requisitions.'
  );
  return unwrapList(data);
};

export const getRequisitionDetails = async (id) => {
  return apiRequest(
    () => apiClient.get(`/requisitions/${id}/`),
    'Failed to load requisition details.'
  );
};

export const createRequisition = async (data) => {
  return apiRequest(
    () => apiClient.post('/requisitions/', data),
    'Failed to create blood requisition.'
  );
};

export const addItem = async (itemData) => {
  return apiRequest(
    () => apiClient.post('/requisition-items/', itemData),
    'Failed to add requisition line item.'
  );
};

export const allocateRequisitionUnit = async (requisitionItemId, unitId) => {
  return apiRequest(
    () =>
      apiClient.post(`/requisition-items/${requisitionItemId}/allocate_unit/`, {
        blood_unit: unitId,
      }),
    'Failed to allocate blood unit to requisition item.'
  );
};

export const approveRequisition = async (id, note = '') => {
  return apiRequest(
    () => apiClient.post(`/requisitions/${id}/approve/`, { note }),
    'Failed to approve requisition.'
  );
};

export const rejectRequisition = async (id, reason) => {
  return apiRequest(
    () => apiClient.post(`/requisitions/${id}/reject/`, { reason }),
    'Failed to reject requisition.'
  );
};

export const dispatchRequisition = async (id, note = '') => {
  return apiRequest(
    () => apiClient.post(`/requisitions/${id}/dispatch/`, { note }),
    'Failed to dispatch requisition.'
  );
};

export const completeRequisition = async (id, note = '') => {
  return apiRequest(
    () => apiClient.post(`/requisitions/${id}/complete/`, { note }),
    'Failed to complete requisition.'
  );
};

export const cancelRequisition = async (id, reason = '') => {
  return apiRequest(
    () => apiClient.post(`/requisitions/${id}/cancel/`, { reason }),
    'Failed to cancel requisition.'
  );
};

export const getRequisitionAuditEvents = async (id) => {
  return apiRequest(
    () => apiClient.get(`/requisitions/${id}/audit-events/`),
    'Failed to load requisition audit history.'
  );
};

export const getRequisitionShortageRecommendations = async (id) => {
  return apiRequest(
    () => apiClient.get(`/requisitions/${id}/shortage-recommendations/`),
    'Failed to load DSS shortage recommendations.'
  );
};

export const requisitionsApi = {
  getRequisitions,
  getRequisitionDetails,
  createRequisition,
  addItem,
  allocateUnit: allocateRequisitionUnit,
};
