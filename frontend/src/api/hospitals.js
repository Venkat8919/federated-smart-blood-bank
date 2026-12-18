/**
 * Hospitals, Blood Banks, Locations, and Cold-Storage Units API.
 * Zero mock fallbacks; strict error propagation.
 */

import { apiClient, apiRequest, unwrapList } from './client';

export const getBloodBanks = async () => {
  const data = await apiRequest(
    () => apiClient.get('/blood-banks/'),
    'Failed to load blood banks.'
  );
  return unwrapList(data);
};

export const getBloodBankDetails = async (id) => {
  return apiRequest(
    () => apiClient.get(`/blood-banks/${id}/`),
    'Failed to load blood bank details.'
  );
};

export const getBankCapacity = async (id) => {
  return apiRequest(
    () => apiClient.get(`/blood-banks/${id}/capacity/`),
    'Failed to load blood bank storage capacity.'
  );
};

export const createBloodBank = async (payload) => {
  return apiRequest(
    () => apiClient.post('/blood-banks/', payload),
    'Failed to enroll blood bank.'
  );
};

export const getBankLocations = async () => {
  const data = await apiRequest(
    () => apiClient.get('/bank-locations/'),
    'Failed to load blood bank locations.'
  );
  return unwrapList(data);
};

export const getHospitals = async () => {
  const data = await apiRequest(
    () => apiClient.get('/hospitals/'),
    'Failed to load hospitals.'
  );
  return unwrapList(data);
};

export const createHospital = async (payload) => {
  return apiRequest(
    () => apiClient.post('/hospitals/', payload),
    'Failed to enroll hospital facility.'
  );
};

export const getStorageUnits = async (bankId) => {
  const params = bankId ? { blood_bank: bankId } : {};
  const data = await apiRequest(
    () => apiClient.get('/storage-units/', { params }),
    'Failed to load storage units.'
  );
  return unwrapList(data);
};

export const createStorageUnit = async (payload) => {
  return apiRequest(
    () => apiClient.post('/storage-units/', payload),
    'Failed to create storage unit.'
  );
};

export const updateStorageUnit = async (id, payload) => {
  return apiRequest(
    () => apiClient.patch(`/storage-units/${id}/`, payload),
    'Failed to update storage unit.'
  );
};

export const deleteStorageUnit = async (id) => {
  return apiRequest(
    () => apiClient.delete(`/storage-units/${id}/`),
    'Failed to delete storage unit.'
  );
};

export const getStorageUnitStatus = async (id) => {
  return apiRequest(
    () => apiClient.get(`/storage-units/${id}/status/`),
    'Failed to load storage unit status.'
  );
};

export const logStorageTemperature = async (id, temperature_c, notes = '') => {
  return apiRequest(
    () => apiClient.post(`/storage-units/${id}/log-temperature/`, { temperature_c, notes }),
    'Failed to record storage temperature reading.'
  );
};

export const createBankLocation = async (payload) => {
  return apiRequest(
    () => apiClient.post('/bank-locations/', payload),
    'Failed to create blood bank location policy.'
  );
};

export const updateBankLocation = async (id, payload) => {
  return apiRequest(
    () => apiClient.patch(`/bank-locations/${id}/`, payload),
    'Failed to update blood bank location policy.'
  );
};

export const hospitalsApi = {
  getBloodBanks,
  getBloodBankDetails,
  getBankCapacity,
  createBloodBank,
  getBankLocations,
  getHospitals,
  createHospital,
  getStorageUnits,
  createStorageUnit,
};
