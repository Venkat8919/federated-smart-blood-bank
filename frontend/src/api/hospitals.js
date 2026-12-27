/**
 * Hospitals, Blood Banks, Locations, and Cold-Storage Units API.
 * Zero mock fallbacks; strict error propagation.
 */

import { apiClient, apiRequest, fetchAllPages } from './client';

export const getBloodBanks = async (params = {}) => {
  return fetchAllPages('/blood-banks/', { params }, 'Failed to load blood banks.');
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

export const getBankLocations = async (params = {}) => {
  return fetchAllPages(
    '/bank-locations/',
    { params },
    'Failed to load blood bank locations.'
  );
};

export const getHospitals = async (params = {}) => {
  return fetchAllPages('/hospitals/', { params }, 'Failed to load hospitals.');
};

export const createHospital = async (payload) => {
  return apiRequest(
    () => apiClient.post('/hospitals/', payload),
    'Failed to enroll hospital facility.'
  );
};

export const getStorageUnits = async (bankId) => {
  const params = bankId ? { blood_bank: bankId } : {};
  return fetchAllPages('/storage-units/', { params }, 'Failed to load storage units.');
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
