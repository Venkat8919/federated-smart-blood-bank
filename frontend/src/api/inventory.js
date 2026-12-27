/**
 * Blood Inventory, Units, Components, Aggregates, TTI Panels & Audit Logs API.
 * Zero mock fallbacks; strict error propagation.
 */

import { apiClient, apiRequest, fetchAllPages } from './client';

export const getComponents = async () => {
  return fetchAllPages('/components/', {}, 'Failed to load blood component types.');
};

export const getBloodTypes = async () => {
  return fetchAllPages('/blood-types/', {}, 'Failed to load blood types.');
};

export const getInventoryUnits = async (filters = {}) => {
  return fetchAllPages(
    '/inventory/',
    { params: filters },
    'Failed to load blood inventory units.'
  );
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
  return fetchAllPages(
    '/tti-tests/',
    { params: filters },
    'Failed to load TTI screening records.'
  );
};

export const sweepExpiredUnits = async (bloodBankId) => {
  const payload = bloodBankId ? { blood_bank: bloodBankId } : {};
  return apiRequest(
    () => apiClient.post('/inventory/sweep_expired/', payload),
    'Failed to run expired unit sweep.'
  );
};

export const getAggregates = async (filters = {}) => {
  return fetchAllPages(
    '/blood-inventory/',
    { params: filters },
    'Failed to load real-time inventory aggregates.'
  );
};

export const recordTtiPanel = async (ttiData) => {
  return apiRequest(
    () => apiClient.post('/tti-tests/', ttiData),
    'Failed to record TTI screening panel.'
  );
};

export const getAuditLogs = async (unitId) => {
  const params = unitId ? { blood_unit: unitId } : {};
  return fetchAllPages('/audit-logs/', { params }, 'Failed to load inventory audit logs.');
};

export const getDiscardLogs = async (params = {}) => {
  return fetchAllPages('/discards/', { params }, 'Failed to load discard logs.');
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
