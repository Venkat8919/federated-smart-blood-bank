/**
 * Blood Inventory, Units, Components, Aggregates, TTI Panels & Audit Logs API.
 * Zero mock fallbacks; strict error propagation.
 */

import { apiClient, apiRequest, unwrapList } from './client';

export const getComponents = async () => {
  const data = await apiRequest(
    () => apiClient.get('/components/'),
    'Failed to load blood component types.'
  );
  return unwrapList(data);
};

export const getBloodTypes = async () => {
  const data = await apiRequest(
    () => apiClient.get('/blood-types/'),
    'Failed to load blood types.'
  );
  return unwrapList(data);
};

export const getInventoryUnits = async (filters = {}) => {
  const data = await apiRequest(
    () => apiClient.get('/inventory/', { params: filters }),
    'Failed to load blood inventory units.'
  );
  return unwrapList(data);
};

export const getUnitDetails = async (id) => {
  return apiRequest(
    () => apiClient.get(`/inventory/${id}/`),
    'Failed to load blood unit details.'
  );
};

export const createBloodUnit = async (unitData) => {
  return apiRequest(
    () => apiClient.post('/inventory/', unitData),
    'Failed to catalog blood unit.'
  );
};

export const transitionStatus = async (unitId, newStatus, reason = '') => {
  return apiRequest(
    () => apiClient.post(`/inventory/${unitId}/transition/`, { status: newStatus, reason }),
    'Failed to transition blood unit status.'
  );
};

export const discardUnit = async (unitId, reason, disposalMethod = 'BIOHAZARD_INCINERATION') => {
  return apiRequest(
    () => apiClient.post(`/inventory/${unitId}/discard/`, { reason, disposal_method: disposalMethod }),
    'Failed to discard blood unit.'
  );
};

export const getTtiTests = async (filters = {}) => {
  const data = await apiRequest(
    () => apiClient.get('/tti-tests/', { params: filters }),
    'Failed to load TTI screening records.'
  );
  return unwrapList(data);
};

export const sweepExpiredUnits = async (bloodBankId) => {
  const payload = bloodBankId ? { blood_bank: bloodBankId } : {};
  return apiRequest(
    () => apiClient.post('/inventory/sweep_expired/', payload),
    'Failed to run expired unit sweep.'
  );
};

export const getAggregates = async (filters = {}) => {
  const data = await apiRequest(
    () => apiClient.get('/blood-inventory/', { params: filters }),
    'Failed to load real-time inventory aggregates.'
  );
  return unwrapList(data);
};

export const recordTtiPanel = async (ttiData) => {
  return apiRequest(
    () => apiClient.post('/tti-tests/', ttiData),
    'Failed to record TTI screening panel.'
  );
};

export const getAuditLogs = async (unitId) => {
  const params = unitId ? { blood_unit: unitId } : {};
  const data = await apiRequest(
    () => apiClient.get('/audit-logs/', { params }),
    'Failed to load inventory audit logs.'
  );
  return unwrapList(data);
};

export const getDiscardLogs = async () => {
  const data = await apiRequest(
    () => apiClient.get('/discards/'),
    'Failed to load discard logs.'
  );
  return unwrapList(data);
};

export const inventoryApi = {
  getComponents,
  getBloodTypes,
  getUnits: getInventoryUnits,
  getUnitDetails,
  createUnit: createBloodUnit,
  transitionStatus,
  sweepExpiredUnits,
  getAggregates,
  recordTtiPanel,
  getAuditLogs,
  getDiscardLogs,
};
