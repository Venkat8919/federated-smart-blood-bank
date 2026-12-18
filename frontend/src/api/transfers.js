/**
 * Inter-Bank Blood Sharing, DSS Recommendations, Full Multi-Party Handshake,
 * and Cold-Chain Telemetry API.
 * Zero mock fallbacks; strictly backed by Django REST services.
 */

import { apiClient, apiRequest, unwrapList } from './client';

export const getTransfers = async (filters = {}) => {
  const data = await apiRequest(
    () => apiClient.get('/transfers/', { params: filters }),
    'Failed to load inter-bank transfers.'
  );
  return unwrapList(data);
};

export const getTransferDetails = async (id) => {
  return apiRequest(
    () => apiClient.get(`/transfers/${id}/`),
    'Failed to load transfer details.'
  );
};

export const initiateTransfer = async (transferData) => {
  return apiRequest(
    () => apiClient.post('/transfers/', transferData),
    'Failed to initiate inter-bank transfer request.'
  );
};

export const supplierApproveTransfer = async (transferId, payload) => {
  return apiRequest(
    () => apiClient.post(`/transfers/${transferId}/supplier_approve/`, payload),
    'Failed to approve and reserve transfer units.'
  );
};

export const supplierRejectTransfer = async (transferId, rejectionReason) => {
  return apiRequest(
    () =>
      apiClient.post(`/transfers/${transferId}/supplier_reject/`, {
        rejection_reason: rejectionReason,
      }),
    'Failed to reject transfer request.'
  );
};

export const requesterConfirmTransfer = async (transferId, comments = '') => {
  return apiRequest(
    () => apiClient.post(`/transfers/${transferId}/requester_confirm/`, { comments }),
    'Failed to confirm transfer terms.'
  );
};

export const packageTransfer = async (transferId, notes = '') => {
  return apiRequest(
    () => apiClient.post(`/transfers/${transferId}/package/`, { notes }),
    'Failed to mark transfer as packaged.'
  );
};

export const dispatchTransfer = async (transferId, dispatchData) => {
  return apiRequest(
    () => apiClient.post(`/transfers/${transferId}/dispatch/`, dispatchData),
    'Failed to dispatch transfer shipment.'
  );
};

export const addTelemetryReading = async (dispatchId, temperature) => {
  return apiRequest(
    () =>
      apiClient.post(`/dispatches/${dispatchId}/add_telemetry/`, {
        temperature,
      }),
    'Failed to log cold-chain telemetry reading.'
  );
};

export const completeTransfer = async (transferId, verifyData) => {
  return apiRequest(
    () => apiClient.post(`/transfers/${transferId}/verify_arrival/`, verifyData),
    'Failed to verify arrival and complete delivery.'
  );
};

export const cancelTransfer = async (transferId, cancellationReason) => {
  return apiRequest(
    () =>
      apiClient.post(`/transfers/${transferId}/cancel/`, {
        cancellation_reason: cancellationReason,
      }),
    'Failed to cancel transfer.'
  );
};

export const getTransferRecommendations = async (shortageIdOrParams) => {
  const params =
    typeof shortageIdOrParams === 'string'
      ? { shortage_id: shortageIdOrParams }
      : shortageIdOrParams;
  const data = await apiRequest(
    () => apiClient.get('/transfers/recommendations/', { params }),
    'Failed to compute transfer DSS recommendations.'
  );
  return Array.isArray(data?.recommendations) ? data.recommendations : unwrapList(data);
};

export const getSurplusInventory = async (bankId, minDaysToExpiry = 2) => {
  const params = { min_days_to_expiry: minDaysToExpiry };
  if (bankId) params.blood_bank = bankId;
  const data = await apiRequest(
    () => apiClient.get('/transfers/surplus/', { params }),
    'Failed to load regional surplus inventory.'
  );
  return Array.isArray(data?.surplus_inventory) ? data.surplus_inventory : unwrapList(data);
};

export const getShortages = async (bankId) => {
  const params = bankId ? { blood_bank: bankId } : {};
  const data = await apiRequest(
    () => apiClient.get('/shortages/', { params }),
    'Failed to load shortage reports.'
  );
  return unwrapList(data);
};

export const reportShortage = async (shortageData) => {
  return apiRequest(
    () => apiClient.post('/shortages/', shortageData),
    'Failed to submit shortage report.'
  );
};

export const transfersApi = {
  getTransfers,
  getTransferDetails,
  initiateTransfer,
  supplierApproveTransfer,
  supplierRejectTransfer,
  requesterConfirmTransfer,
  packageTransfer,
  dispatchTransfer,
  addTelemetryReading,
  completeTransfer,
  cancelTransfer,
  getRecommendations: getTransferRecommendations,
  getSurplus: getSurplusInventory,
  getShortages,
  reportShortage,
};
