/**
 * Hospitals, Blood Banks, and Cold-Storage Units API.
 */

import { apiClient, safeApiCall } from './client';
import { mockBloodBanks, mockHospitals } from './fixtures';

export const getBloodBanks = async () => {
  const res = await safeApiCall(() => apiClient.get('/blood-banks/'), { results: mockBloodBanks });
  return res?.results || res || mockBloodBanks;
};

export const getBloodBankDetails = async (id) => {
  const fallback = mockBloodBanks.find((b) => b.id === id) || mockBloodBanks[0];
  return safeApiCall(() => apiClient.get(`/blood-banks/${id}/`), fallback);
};

export const getBankCapacity = async (id) => {
  return safeApiCall(() => apiClient.get(`/blood-banks/${id}/capacity/`), {
    total_capacity: 450,
    operational_capacity: 420,
    active_units_count: 3,
  });
};

export const createBloodBank = async (data) => {
  const fallback = {
    id: `bb-${Date.now().toString().slice(-4)}`,
    name: data.name,
    license_number: data.license_number,
    contact_phone: data.contact_phone,
    contact_email: data.contact_email,
    address: data.address,
    city: data.city,
    latitude: data.latitude || 12.9716,
    longitude: data.longitude || 77.5946,
  };
  return safeApiCall(() => apiClient.post('/blood-banks/', data), fallback);
};

export const getHospitals = async () => {
  const res = await safeApiCall(() => apiClient.get('/hospitals/'), { results: mockHospitals });
  return res?.results || res || mockHospitals;
};

export const createHospital = async (data) => {
  const fallback = {
    id: `hosp-${Date.now().toString().slice(-4)}`,
    name: data.name,
    license_number: data.license_number,
    trauma_level: data.trauma_level || 'LEVEL_1',
    trauma_level_display: data.trauma_level === 'LEVEL_1' ? 'Level 1 Comprehensive Trauma' : 'Level 2 Regional Trauma',
    contact_phone: data.contact_phone,
    contact_email: data.contact_email,
    address: data.address,
    city: data.city || 'Bengaluru',
    latitude: data.latitude || 12.96,
    longitude: data.longitude || 77.58,
  };
  return safeApiCall(() => apiClient.post('/hospitals/', data), fallback);
};

export const getStorageUnits = async (bankId) => {
  const url = bankId ? `/storage-units/?blood_bank=${bankId}` : '/storage-units/';
  const res = await safeApiCall(() => apiClient.get(url), { results: [] });
  return res?.results || res || [];
};

export const createStorageUnit = async (data) => {
  return safeApiCall(() => apiClient.post('/storage-units/', data), { success: true, ...data });
};

export const hospitalsApi = {
  getBloodBanks,
  getBloodBankDetails,
  getBankCapacity,
  createBloodBank,
  getHospitals,
  createHospital,
  getStorageUnits,
  createStorageUnit,
};
