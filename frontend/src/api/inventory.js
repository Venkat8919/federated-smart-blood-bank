/**
 * Blood Inventory, Units, Aggregates & TTI Panels API.
 */

import { apiClient, safeApiCall } from './client';
import { mockBloodUnits, mockInventoryAggregates } from './fixtures';

export const getInventoryUnits = async (filters = {}) => {
  const params = new URLSearchParams(filters).toString();
  const url = `/inventory/${params ? `?${params}` : ''}`;
  const fallback = { count: mockBloodUnits.length, results: mockBloodUnits };
  const res = await safeApiCall(() => apiClient.get(url), fallback);
  return res?.results || res || [];
};

export const getUnitDetails = async (id) => {
  const fallback = mockBloodUnits.find((u) => u.id === id) || mockBloodUnits[0];
  return safeApiCall(() => apiClient.get(`/inventory/${id}/`), fallback);
};

export const createBloodUnit = async (unitData) => {
  const fallback = {
    id: `unit-${Date.now().toString().slice(-4)}`,
    unit_barcode: unitData.unit_barcode || `BAG-${Date.now().toString().slice(-6)}`,
    blood_group: unitData.blood_group,
    blood_group_display: unitData.blood_group?.replace('_', ' ').replace('POSITIVE', '+').replace('NEGATIVE', '-'),
    component_name: unitData.component_name || 'Packed Red Blood Cells (PRBC)',
    volume_ml: unitData.volume_ml || 300,
    status: 'AVAILABLE',
    status_display: 'Available (Certified Safe)',
    storage_unit_name: unitData.storage_unit_name || 'Main Red Cell Refrigerator (2-6°C)',
    blood_bank_name: 'Metro Central Blood Bank',
    collection_date: new Date().toISOString(),
    expiry_date: new Date(Date.now() + 35 * 24 * 3600 * 1000).toISOString(),
    tti_status: 'Certified Safe',
    is_expired: false,
    is_allocatable: true,
  };
  return safeApiCall(() => apiClient.post('/inventory/', unitData), fallback);
};

export const transitionStatus = async (unitId, newStatus, reason = '') => {
  return safeApiCall(
    () => apiClient.post(`/inventory/${unitId}/transition/`, { status: newStatus, reason }),
    { success: true, unitId, newStatus }
  );
};

export const sweepExpiredUnits = async (bloodBankId) => {
  return safeApiCall(
    () => apiClient.post('/inventory/sweep_expired/', { blood_bank: bloodBankId }),
    { success: true, expired_quarantined: 1 }
  );
};

export const getAggregates = async (filters = {}) => {
  const params = new URLSearchParams(filters).toString();
  const url = `/blood-inventory/${params ? `?${params}` : ''}`;
  const fallback = { count: mockInventoryAggregates.length, results: mockInventoryAggregates };
  const res = await safeApiCall(() => apiClient.get(url), fallback);
  return res?.results || res || [];
};

export const recordTtiPanel = async (ttiData) => {
  return safeApiCall(() => apiClient.post('/tti-tests/', ttiData), { success: true, ...ttiData });
};

export const getAuditLogs = async (unitId) => {
  const url = unitId ? `/audit-logs/?blood_unit=${unitId}` : '/audit-logs/';
  const res = await safeApiCall(() => apiClient.get(url), { results: [] });
  return res?.results || res || [];
};

export const inventoryApi = {
  getUnits: getInventoryUnits,
  getUnitDetails,
  createUnit: createBloodUnit,
  transitionStatus,
  sweepExpiredUnits,
  getAggregates,
  recordTtiPanel,
  getAuditLogs,
};
