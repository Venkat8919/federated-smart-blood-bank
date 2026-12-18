/**
 * Donors, Screenings, Donation Camps, and Phlebotomy Records API.
 * Strictly communicates with Django REST APIs; zero mock fallbacks.
 */

import { apiClient, apiRequest, unwrapList } from './client';

export const getDonors = async (filters = {}) => {
  const data = await apiRequest(
    () => apiClient.get('/donors/', { params: filters }),
    'Failed to load donors.'
  );
  return unwrapList(data);
};

export const getMyDonorProfile = async () => {
  return apiRequest(
    () => apiClient.get('/donors/me/'),
    'No donor profile linked to this account.'
  );
};

export const updateMyDonorProfile = async (payload) => {
  return apiRequest(
    () => apiClient.patch('/donors/me/', payload),
    'Failed to update donor profile.'
  );
};

export const registerMyDonorProfile = async (payload) => {
  return apiRequest(
    () => apiClient.post('/donors/register-profile/', payload),
    'Failed to create donor profile.'
  );
};

export const getMyDonationHistory = async () => {
  return apiRequest(
    () => apiClient.get('/donors/my-history/'),
    'Failed to load your donation history.'
  );
};

export const getMyScreenings = async () => {
  return apiRequest(
    () => apiClient.get('/donors/my-screenings/'),
    'Failed to load your screening history.'
  );
};

export const getMyEligibility = async () => {
  return apiRequest(
    () => apiClient.get('/donors/my-eligibility/'),
    'Failed to load donation eligibility.'
  );
};

export const getMyDonorNotifications = async () => {
  return apiRequest(
    () => apiClient.get('/donors/my-notifications/'),
    'Failed to load notifications.'
  );
};

export const assignDonorBank = async (donorId, bloodBankId) => {
  return apiRequest(
    () => apiClient.post(`/donors/${donorId}/assign-bank/`, { blood_bank: bloodBankId }),
    'Failed to assign donor to blood bank.'
  );
};

export const getAppointments = async (filters = {}) => {
  const data = await apiRequest(
    () => apiClient.get('/appointments/', { params: filters }),
    'Failed to load donation appointments.'
  );
  return unwrapList(data);
};

export const createAppointment = async (payload) => {
  return apiRequest(
    () => apiClient.post('/appointments/', payload),
    'Failed to request donation appointment.'
  );
};

export const confirmAppointment = async (id) => {
  return apiRequest(
    () => apiClient.post(`/appointments/${id}/confirm/`),
    'Failed to confirm appointment.'
  );
};

export const rejectAppointment = async (id, reason) => {
  return apiRequest(
    () => apiClient.post(`/appointments/${id}/reject/`, { reason }),
    'Failed to reject appointment.'
  );
};

export const completeAppointment = async (id) => {
  return apiRequest(
    () => apiClient.post(`/appointments/${id}/complete/`),
    'Failed to mark appointment complete.'
  );
};

export const cancelAppointment = async (id) => {
  return apiRequest(
    () => apiClient.post(`/appointments/${id}/cancel/`),
    'Failed to cancel appointment.'
  );
};

export const getDonorDetails = async (id) => {
  return apiRequest(
    () => apiClient.get(`/donors/${id}/`),
    'Failed to load donor details.'
  );
};

export const createDonor = async (donorData) => {
  return apiRequest(
    () => apiClient.post('/donors/', donorData),
    'Failed to register donor.'
  );
};

export const updateDonor = async (id, donorData) => {
  return apiRequest(
    () => apiClient.patch(`/donors/${id}/`, donorData),
    'Failed to update donor.'
  );
};

export const checkEligibility = async (donorId) => {
  return apiRequest(
    () => apiClient.get(`/donors/${donorId}/eligibility/`),
    'Failed to check donor eligibility.'
  );
};

export const getScreenings = async (filters = {}) => {
  const data = await apiRequest(
    () => apiClient.get('/screenings/', { params: filters }),
    'Failed to load health screenings.'
  );
  return unwrapList(data);
};

export const recordScreening = async (screeningData) => {
  return apiRequest(
    () => apiClient.post('/screenings/', screeningData),
    'Failed to record health screening.'
  );
};

export const getCamps = async () => {
  const data = await apiRequest(
    () => apiClient.get('/camps/'),
    'Failed to load donation camps.'
  );
  return unwrapList(data);
};

export const createCamp = async (campData) => {
  return apiRequest(
    () => apiClient.post('/camps/', campData),
    'Failed to create donation camp.'
  );
};

export const getDonations = async (filters = {}) => {
  const data = await apiRequest(
    () => apiClient.get('/donations/', { params: filters }),
    'Failed to load donation records.'
  );
  return unwrapList(data);
};

export const createDonation = async (donationData) => {
  return apiRequest(
    () => apiClient.post('/donations/', donationData),
    'Failed to record phlebotomy session.'
  );
};

export const donorsApi = {
  getDonors,
  getMyDonorProfile,
  getDonorDetails,
  createDonor,
  updateDonor,
  checkEligibility,
  getScreenings,
  recordScreening,
  getCamps,
  createCamp,
  getDonationRecords: getDonations,
  recordDonation: createDonation,
};
