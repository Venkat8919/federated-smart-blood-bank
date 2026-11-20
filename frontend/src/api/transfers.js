/**
 * Inter-Bank Blood Sharing, DSS Recommendations & Transfer Tracking API.
 */

import { apiClient, safeApiCall } from './client';
import { mockTransfers } from './fixtures';

export const mockShortagesList = [
  {
    id: "short-001",
    report_number: "SHT-20261120-BLR-01",
    blood_bank_name: "Metro Central Blood Bank (BLR-NODE-01)",
    blood_group: "O_NEGATIVE",
    blood_group_display: "O-",
    component_name: "Packed Red Blood Cells (PRBC)",
    quantity_needed: 4,
    priority: "EMERGENCY_CODE_RED",
    priority_display: "Emergency Code Red",
    reason: "Trauma ICU surge depleted O- buffer below minimum 5 units threshold",
    created_at: "2026-11-20T21:00:00Z"
  },
  {
    id: "short-002",
    report_number: "SHT-20261120-BLR-02",
    blood_bank_name: "Metro Central Blood Bank (BLR-NODE-01)",
    blood_group: "AB_NEGATIVE",
    blood_group_display: "AB-",
    component_name: "Packed Red Blood Cells (PRBC)",
    quantity_needed: 2,
    priority: "URGENT",
    priority_display: "Urgent Need",
    reason: "Pediatric cardiac bypass procedure scheduled tomorrow morning",
    created_at: "2026-11-20T21:30:00Z"
  }
];

export const mockSurplusList = [
  {
    blood_bank_name: "Heritage Regional Blood Bank (Mysuru)",
    blood_group: "O_NEGATIVE",
    blood_group_display: "O-",
    component_name: "Packed Red Blood Cells (PRBC)",
    surplus_quantity: 6,
    storage_spec: "Monitored Refrigerator 2-6°C",
  },
  {
    blood_bank_name: "Apex Regional Transfusion Center (Mangaluru)",
    blood_group: "AB_POSITIVE",
    blood_group_display: "AB+",
    component_name: "Fresh Frozen Plasma (FFP)",
    surplus_quantity: 12,
    storage_spec: "Deep Freezer ≤ -20°C",
  },
  {
    blood_bank_name: "Heritage Regional Blood Bank (Mysuru)",
    blood_group: "A_POSITIVE",
    blood_group_display: "A+",
    component_name: "Packed Red Blood Cells (PRBC)",
    surplus_quantity: 14,
    storage_spec: "Monitored Refrigerator 2-6°C",
  }
];

export const mockRecommendationsList = [
  {
    id: "rec-001",
    supplying_bank_id: "bb-heritage-02",
    supplying_bank_name: "Heritage Regional Blood Bank (Mysuru)",
    supplying_bank_city: "Mysuru (142 km)",
    distance_km: 142.5,
    estimated_transit_hours: 3.1,
    composite_tfi_score: 0.89,
    available_surplus_units: 6,
    blood_compatibility: "Identical ABO/Rh Match",
    shelf_life_margin_hours: 720,
  },
  {
    id: "rec-002",
    supplying_bank_id: "bb-apex-03",
    supplying_bank_name: "Apex Regional Transfusion Center (Mangaluru)",
    supplying_bank_city: "Mangaluru (340 km)",
    distance_km: 340.0,
    estimated_transit_hours: 6.8,
    composite_tfi_score: 0.73,
    available_surplus_units: 4,
    blood_compatibility: "Identical ABO/Rh Match",
    shelf_life_margin_hours: 650,
  }
];

export const getTransfers = async (filters = {}) => {
  const params = new URLSearchParams(filters).toString();
  const url = `/transfers/${params ? `?${params}` : ''}`;
  const fallback = { count: mockTransfers.length, results: mockTransfers };
  const res = await safeApiCall(() => apiClient.get(url), fallback);
  return res?.results || res || [];
};

export const getTransferDetails = async (id) => {
  const fallback = mockTransfers.find((t) => t.id === id) || mockTransfers[0];
  return safeApiCall(() => apiClient.get(`/transfers/${id}/`), fallback);
};

export const initiateTransfer = async (transferData) => {
  const fallback = {
    id: `trf-${Date.now().toString().slice(-4)}`,
    transfer_number: `TRF-20261121-${Date.now().toString().slice(-4)}`,
    requesting_bank_name: "Metro Central Blood Bank (BLR-NODE-01)",
    supplying_bank_name: "Heritage Regional Blood Bank (Mysuru)",
    blood_group: "O_NEGATIVE",
    blood_group_display: "O-",
    component_name: "Packed Red Blood Cells (PRBC)",
    units_requested: transferData.quantity || 4,
    units_approved: transferData.quantity || 4,
    priority: "EMERGENCY_CODE_RED",
    priority_display: "Emergency Code Red",
    status: "IN_TRANSIT",
    status_display: "In Transit (Cold-Chain Verified)",
    dispatch: {
      shipping_container_code: "BOX-COOLER-88",
      courier_service_name: "MediExpress Rapid Courier",
      courier_contact: "+91-9988776655",
      dispatch_temperature: 4.2,
      dispatched_at: new Date().toISOString(),
      temperature_readings: [
        { temperature_celsius: 4.2, logged_at: "20:00", is_alert: false },
        { temperature_celsius: 4.5, logged_at: "21:00", is_alert: false },
      ]
    },
    created_at: new Date().toISOString()
  };
  return safeApiCall(() => apiClient.post('/transfers/', transferData), fallback);
};

export const getTransferRecommendations = async (shortageId) => {
  return safeApiCall(
    () => apiClient.get(`/transfers/recommendations/?shortage_id=${shortageId}`),
    mockRecommendationsList
  );
};

export const getSurplusInventory = async (bankId) => {
  const url = bankId ? `/transfers/surplus/?blood_bank=${bankId}` : '/transfers/surplus/';
  const res = await safeApiCall(() => apiClient.get(url), { surplus_inventory: mockSurplusList });
  return res?.surplus_inventory || res || mockSurplusList;
};

export const getShortages = async (bankId) => {
  const url = bankId ? `/shortages/?blood_bank=${bankId}` : '/shortages/';
  const res = await safeApiCall(() => apiClient.get(url), { results: mockShortagesList });
  return res?.results || res || mockShortagesList;
};

export const reportShortage = async (shortageData) => {
  const fallback = {
    id: `short-${Date.now().toString().slice(-4)}`,
    report_number: `SHT-20261121-${Date.now().toString().slice(-4)}`,
    blood_bank_name: "Metro Central Blood Bank (BLR-NODE-01)",
    blood_group: shortageData.blood_group,
    blood_group_display: shortageData.blood_group?.replace('_POSITIVE', '+').replace('_NEGATIVE', '-'),
    component_name: "Packed Red Blood Cells (PRBC)",
    quantity_needed: shortageData.quantity_needed,
    priority: shortageData.priority,
    priority_display: "Emergency Code Red",
    reason: shortageData.reason,
    created_at: new Date().toISOString()
  };
  return safeApiCall(() => apiClient.post('/shortages/', shortageData), fallback);
};

export const completeTransfer = async (transferId, verifyData) => {
  return safeApiCall(
    () => apiClient.post(`/transfers/${transferId}/verify_arrival/`, verifyData),
    { success: true, transferId, ...verifyData }
  );
};

export const dispatchTransfer = async (transferId, dispatchData) => {
  return safeApiCall(
    () => apiClient.post(`/transfers/${transferId}/dispatch/`, dispatchData),
    { success: true, transferId, ...dispatchData }
  );
};

export const transfersApi = {
  getTransfers,
  getTransferDetails,
  initiateTransfer,
  getRecommendations: getTransferRecommendations,
  getSurplus: getSurplusInventory,
  getShortages,
  reportShortage,
  completeTransfer,
  dispatchTransfer,
};
