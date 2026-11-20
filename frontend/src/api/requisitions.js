/**
 * Blood Requisitions and Item Allocations API.
 */

import { apiClient, safeApiCall } from './client';
import { mockRequisitions } from './fixtures';

export const getRequisitions = async (filters = {}) => {
  const params = new URLSearchParams(filters).toString();
  const url = `/requisitions/${params ? `?${params}` : ''}`;
  const fallback = { count: mockRequisitions.length, results: mockRequisitions };
  const res = await safeApiCall(() => apiClient.get(url), fallback);
  return res?.results || res || [];
};

export const getRequisitionDetails = async (id) => {
  const fallback = mockRequisitions.find((r) => r.id === id) || mockRequisitions[0];
  return safeApiCall(() => apiClient.get(`/requisitions/${id}/`), fallback);
};

export const createRequisition = async (data) => {
  const fallback = {
    id: `req-${Date.now().toString().slice(-4)}`,
    requisition_number: `REQ-2026-${Date.now().toString().slice(-4)}`,
    hospital_name: 'Victoria Comprehensive Trauma Hospital',
    target_blood_bank_name: 'Metro Central Blood Bank',
    patient_token: data.patient_token || 'PT-EMERGENCY',
    urgency: data.urgency || 'EMERGENCY_CODE_RED',
    urgency_display: data.urgency === 'EMERGENCY_CODE_RED' ? 'Emergency Code Red' : 'Urgent',
    status: 'PENDING',
    status_display: 'Pending Crossmatch & Allocation',
    clinical_indication: data.clinical_indication,
    required_by: new Date(Date.now() + 4 * 3600 * 1000).toISOString(),
    created_at: new Date().toISOString(),
    items: [
      {
        id: `item-${Date.now().toString().slice(-3)}`,
        blood_group: data.blood_group,
        blood_group_display: data.blood_group?.replace('_POSITIVE', '+').replace('_NEGATIVE', '-'),
        component_name: data.component === 'comp-prbc' ? 'Packed Red Blood Cells (PRBC)' : 'Platelet Concentrate',
        units_requested: data.quantity || 2,
        units_allocated: 0,
      },
    ],
  };
  return safeApiCall(() => apiClient.post('/requisitions/', data), fallback);
};

export const allocateRequisitionUnit = async (requisitionId, unitId) => {
  return safeApiCall(
    () => apiClient.post(`/requisition-items/${requisitionId}/allocate_unit/`, { blood_unit: unitId }),
    { success: true, requisitionId, unitId }
  );
};

export const addItem = async (itemData) => {
  return safeApiCall(() => apiClient.post('/requisition-items/', itemData), { success: true, ...itemData });
};

export const requisitionsApi = {
  getRequisitions,
  getRequisitionDetails,
  createRequisition,
  allocateUnit: allocateRequisitionUnit,
  addItem,
};
