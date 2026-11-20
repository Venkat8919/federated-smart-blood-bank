/**
 * Donors, Screenings, Donation Camps, and Phlebotomy Records API.
 */

import { apiClient, safeApiCall } from './client';
import { mockDonors } from './fixtures';

export const mockDonationsList = [
  {
    id: "don-001",
    donation_number: "DIN-20261120-001",
    donor_name: "Anand Rao",
    blood_group: "O_NEGATIVE",
    blood_group_display: "O-",
    donation_type: "VOLUNTARY_CAMP",
    donation_type_display: "Voluntary Camp",
    volume_ml: 450,
    hemoglobin: 14.2,
    blood_pressure: "120/80",
    pulse: 72,
    collection_date: "2026-11-20T10:30:00Z",
    created_at: "2026-11-20T10:30:00Z"
  },
  {
    id: "don-002",
    donation_number: "DIN-20261120-002",
    donor_name: "Mohammed Tariq",
    blood_group: "AB_POSITIVE",
    blood_group_display: "AB+",
    donation_type: "WALK_IN",
    donation_type_display: "Walk-in Center",
    volume_ml: 450,
    hemoglobin: 15.0,
    blood_pressure: "118/76",
    pulse: 68,
    collection_date: "2026-11-20T14:15:00Z",
    created_at: "2026-11-20T14:15:00Z"
  }
];

export const getDonors = async (filters = {}) => {
  const params = new URLSearchParams(filters).toString();
  const url = `/donors/${params ? `?${params}` : ''}`;
  const fallback = { count: mockDonors.length, results: mockDonors };
  const res = await safeApiCall(() => apiClient.get(url), fallback);
  return res?.results || res || [];
};

export const getDonorDetails = async (id) => {
  const fallback = mockDonors.find((d) => d.id === id) || mockDonors[0];
  return safeApiCall(() => apiClient.get(`/donors/${id}/`), fallback);
};

export const createDonor = async (donorData) => {
  const fallback = {
    id: `donor-${Date.now().toString().slice(-4)}`,
    first_name: donorData.first_name,
    last_name: donorData.last_name,
    national_id: donorData.national_id,
    date_of_birth: donorData.date_of_birth,
    gender: donorData.gender,
    blood_group: donorData.blood_group,
    blood_group_display: donorData.blood_group?.replace('_POSITIVE', '+').replace('_NEGATIVE', '-'),
    phone_number: donorData.phone_number,
    email: donorData.email,
    city: donorData.city || 'Bengaluru',
    last_donation_date: null,
    is_eligible: true,
    total_donations: 0,
    is_permanently_deferred: false
  };
  return safeApiCall(() => apiClient.post('/donors/', donorData), fallback);
};

export const checkEligibility = async (donorId) => {
  return safeApiCall(() => apiClient.get(`/donors/${donorId}/eligibility/`), {
    is_eligible: true,
    reason: 'Eligible to donate under standard clinical criteria.',
  });
};

export const recordScreening = async (screeningData) => {
  return safeApiCall(() => apiClient.post('/screenings/', screeningData), { success: true, ...screeningData });
};

export const getCamps = async () => {
  const res = await safeApiCall(() => apiClient.get('/camps/'), { results: [] });
  return res?.results || res || [];
};

export const createCamp = async (campData) => {
  return safeApiCall(() => apiClient.post('/camps/', campData), { success: true, ...campData });
};

export const getDonations = async (filters = {}) => {
  const params = new URLSearchParams(filters).toString();
  const url = `/donations/${params ? `?${params}` : ''}`;
  const res = await safeApiCall(() => apiClient.get(url), { results: mockDonationsList });
  return res?.results || res || mockDonationsList;
};

export const createDonation = async (donationData) => {
  const fallback = {
    id: `don-${Date.now().toString().slice(-4)}`,
    donation_number: `DIN-20261121-${Date.now().toString().slice(-4)}`,
    donor_name: "Registered Donor",
    blood_group: "O_POSITIVE",
    blood_group_display: "O+",
    donation_type: donationData.donation_type,
    donation_type_display: "Voluntary Camp",
    volume_ml: donationData.volume_ml || 450,
    hemoglobin: donationData.hemoglobin || 13.5,
    blood_pressure: donationData.blood_pressure || "120/80",
    pulse: donationData.pulse || 72,
    collection_date: new Date().toISOString(),
    created_at: new Date().toISOString()
  };
  return safeApiCall(() => apiClient.post('/donations/', donationData), fallback);
};

export const donorsApi = {
  getDonors,
  getDonorDetails,
  createDonor,
  checkEligibility,
  recordScreening,
  getCamps,
  createCamp,
  getDonationRecords: getDonations,
  recordDonation: createDonation,
};
