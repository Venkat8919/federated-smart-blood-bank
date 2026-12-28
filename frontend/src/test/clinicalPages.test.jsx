import React from 'react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

const authState = { current: null };

vi.mock('../context/AuthContext', () => ({
  useAuth: () => authState.current,
}));

vi.mock('../api/inventory', () => ({
  getInventoryUnits: vi.fn(),
  getAggregates: vi.fn(),
  getComponents: vi.fn(),
  createBloodUnit: vi.fn(),
  sweepExpiredUnits: vi.fn(),
  discardUnit: vi.fn(),
}));

vi.mock('../api/hospitals', () => ({
  getBloodBanks: vi.fn(),
  getHospitals: vi.fn(),
  getStorageUnits: vi.fn(),
}));

vi.mock('../api/donors', () => ({
  getDonations: vi.fn(),
  getMyDonorProfile: vi.fn(),
  registerMyDonorProfile: vi.fn(),
  updateMyDonorProfile: vi.fn(),
  getMyDonationHistory: vi.fn(),
  getMyScreenings: vi.fn(),
  getMyEligibility: vi.fn(),
  getMyDonorNotifications: vi.fn(),
  getCamps: vi.fn(),
  getAppointments: vi.fn(),
  createAppointment: vi.fn(),
  cancelAppointment: vi.fn(),
}));

vi.mock('../api/requisitions', () => ({
  getRequisitions: vi.fn(),
  createRequisition: vi.fn(),
  addItem: vi.fn(),
  approveRequisition: vi.fn(),
  rejectRequisition: vi.fn(),
  cancelRequisition: vi.fn(),
  dispatchRequisition: vi.fn(),
  completeRequisition: vi.fn(),
  allocateRequisitionUnit: vi.fn(),
  getRequisitionShortageRecommendations: vi.fn(),
}));

vi.mock('../api/transfers', () => ({
  getTransfers: vi.fn(),
  supplierApproveTransfer: vi.fn(),
  supplierRejectTransfer: vi.fn(),
  requesterConfirmTransfer: vi.fn(),
  packageTransfer: vi.fn(),
  dispatchTransfer: vi.fn(),
  addTelemetryReading: vi.fn(),
  completeTransfer: vi.fn(),
  cancelTransfer: vi.fn(),
}));

import * as inventoryApi from '../api/inventory';
import * as hospitalsApi from '../api/hospitals';
import * as donorsApi from '../api/donors';
import * as requestsApi from '../api/requisitions';
import * as transfersApi from '../api/transfers';
import { BloodInventoryPage } from '../pages/BloodInventoryPage';
import { BloodRequestsPage } from '../pages/BloodRequestsPage';
import { TransferTrackingPage } from '../pages/TransferTrackingPage';
import { DonorPortalPage } from '../pages/DonorPortalPage';

describe('Clinical Workflows & Sprint 1/2 Regression Guards', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    inventoryApi.getComponents.mockResolvedValue([{ id: 1, name: 'PRBC', code: 'PACKED_RED_BLOOD_CELLS' }]);
    hospitalsApi.getBloodBanks.mockResolvedValue([{ id: 'b1', name: 'Apex Bank' }]);
    hospitalsApi.getHospitals.mockResolvedValue([{ id: 'h1', name: 'General Hospital' }]);
    hospitalsApi.getStorageUnits.mockResolvedValue([{ id: 's1', unit_name: 'Cooler A', blood_bank: 'b1', target_temp_min: 2, target_temp_max: 6 }]);
    donorsApi.getDonations.mockResolvedValue([{ id: 'd1', blood_bank: 'b1', donation_number: 'DIN-1' }]);
  });

  it('BloodInventoryPage uses aggregate endpoint for HOSPITAL_STAFF and never calls /inventory/', async () => {
    authState.current = {
      user: { role: 'HOSPITAL_STAFF', hospital: 'h1' },
      isSystemAdmin: false,
      isBankAdmin: false,
      isBankStaff: false,
      isHospitalStaff: true,
    };
    inventoryApi.getAggregates.mockResolvedValueOnce([
      {
        id: 'agg-1',
        blood_bank_name: 'Apex Bank',
        blood_group: 'O_POSITIVE',
        blood_group_display: 'O+',
        component_name: 'PRBC',
        component_type: 1,
        available_units: 12,
        reserved_units: 2,
        quarantine_units: 1,
        expired_units: 0,
        total_units: 15,
      },
    ]);

    render(<BloodInventoryPage />);
    expect(await screen.findByText(/Read-only hospital stock view/i)).toBeInTheDocument();
    expect(screen.getAllByText('12').length).toBeGreaterThanOrEqual(1);
    expect(inventoryApi.getAggregates).toHaveBeenCalledTimes(1);
    expect(inventoryApi.getInventoryUnits).not.toHaveBeenCalled();
    expect(screen.queryByRole('button', { name: /Catalog New Unit/i })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Discard/i })).not.toBeInTheDocument();
  });

  it('BloodInventoryPage discard action reloads inventory cleanly without loadData ReferenceError', async () => {
    const user = userEvent.setup();
    vi.spyOn(window, 'prompt').mockReturnValue('Damaged bag');
    authState.current = {
      user: { role: 'BANK_STAFF', blood_bank: 'b1' },
      isSystemAdmin: false,
      isBankAdmin: false,
      isBankStaff: true,
    };
    inventoryApi.getInventoryUnits.mockResolvedValue([
      {
        id: 'u1',
        unit_barcode: 'ISBT-TEST-01',
        blood_group: 'O_POSITIVE',
        blood_group_display: 'O+',
        component_name: 'PRBC',
        component_type: 1,
        volume_ml: 350,
        storage_unit_name: 'Cooler A',
        blood_bank_name: 'Apex Bank',
        status: 'AVAILABLE',
        status_display: 'Available',
        expiry_date: new Date(Date.now() + 86400000 * 10).toISOString(),
        is_expired: false,
        tti_test: { overall_safe: true },
      },
    ]);
    inventoryApi.discardUnit.mockResolvedValueOnce({ id: 'disc-1' });

    render(<BloodInventoryPage />);
    expect(await screen.findByText('ISBT-TEST-01')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Discard' }));

    await waitFor(() => expect(inventoryApi.discardUnit).toHaveBeenCalledWith('u1', 'Damaged bag'));
    await waitFor(() => expect(inventoryApi.getInventoryUnits).toHaveBeenCalledTimes(2));
    expect(await screen.findByText(/discarded and logged/i)).toBeInTheDocument();
  });

  it('BloodRequestsPage hides Allocate Unit on REJECTED, DISPATCHED, IN_TRANSIT, CANCELLED, and COMPLETED', async () => {
    authState.current = {
      user: { role: 'BANK_STAFF', blood_bank: 'b1' },
      isSystemAdmin: false,
      isBankAdmin: false,
      isBankStaff: true,
      isHospitalStaff: false,
    };
    inventoryApi.getInventoryUnits.mockResolvedValue([]);
    requestsApi.getRequisitions.mockResolvedValueOnce(
      ['PENDING', 'APPROVED', 'PARTIALLY_ALLOCATED', 'REJECTED', 'DISPATCHED', 'IN_TRANSIT', 'CANCELLED', 'COMPLETED'].map(
        (st, idx) => ({
          id: `r-${idx}`,
          requisition_number: `REQ-${st}`,
          hospital_name: 'General Hospital',
          target_blood_bank_name: 'Apex Bank',
          status: st,
          status_display: st,
          urgency: 'ROUTINE',
          urgency_display: 'Routine',
          required_by: new Date(Date.now() + 86400000).toISOString(),
          items: [
            {
              id: `it-${idx}`,
              blood_group: 'O_POSITIVE',
              blood_group_display: 'O+',
              component_name: 'PRBC',
              units_requested: 2,
              units_allocated: 0,
            },
          ],
        })
      )
    );

    render(<BloodRequestsPage />);
    expect(await screen.findByText('REQ-PENDING')).toBeInTheDocument();
    // Only PENDING, APPROVED, and PARTIALLY_ALLOCATED should render Allocate Unit
    expect(screen.getAllByRole('button', { name: 'Allocate Unit' })).toHaveLength(3);
  });

  it('TransferTrackingPage requires explicit unchecked crossmatch acknowledgement before authorizing', async () => {
    const user = userEvent.setup();
    authState.current = {
      user: { role: 'BANK_STAFF', blood_bank: 'b-sup' },
      isSystemAdmin: false,
      isBankAdmin: false,
      isBankStaff: true,
    };
    transfersApi.getTransfers.mockResolvedValue([
      {
        id: 't1',
        transfer_number: 'TRF-001',
        status: 'REQUESTED',
        status_display: 'Requested',
        requesting_bank: 'b-req',
        requesting_bank_name: 'Horizon Bank',
        supplying_bank: 'b-sup',
        supplying_bank_name: 'Apex Bank',
        blood_group: 'O_POSITIVE',
        blood_group_display: 'O+',
        component_code: 'PACKED_RED_BLOOD_CELLS',
        component_name: 'PRBC',
        units_requested: 1,
        units_approved: 0,
        priority: 'ROUTINE',
        items: [],
        approvals: [],
      },
    ]);
    transfersApi.supplierApproveTransfer.mockResolvedValueOnce({ id: 't1', status: 'SUPPLIER_APPROVED' });

    render(<TransferTrackingPage />);
    expect(await screen.findByText('TRF-001')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: /Approve & Reserve/i }));

    const checkbox = screen.getByRole('checkbox');
    const submitBtn = screen.getByRole('button', { name: /Authorize & Reserve/i });
    expect(checkbox).not.toBeChecked();
    expect(submitBtn).toBeDisabled();

    await user.click(checkbox);
    expect(checkbox).toBeChecked();
    expect(submitBtn).toBeEnabled();

    await user.click(submitBtn);
    await waitFor(() =>
      expect(transfersApi.supplierApproveTransfer).toHaveBeenCalledWith(
        't1',
        expect.objectContaining({ crossmatch_acknowledged: true })
      )
    );
  });

  it('TransferTrackingPage enforces strict sequence buttons (no premature Package or Dispatch)', async () => {
    authState.current = {
      user: { role: 'BANK_STAFF', blood_bank: 'b-sup' },
      isSystemAdmin: false,
      isBankAdmin: false,
      isBankStaff: true,
    };
    const base = {
      requesting_bank: 'b-req',
      requesting_bank_name: 'Horizon Bank',
      supplying_bank: 'b-sup',
      supplying_bank_name: 'Apex Bank',
      blood_group: 'O_POSITIVE',
      blood_group_display: 'O+',
      component_code: 'PACKED_RED_BLOOD_CELLS',
      component_name: 'PRBC',
      units_requested: 1,
      units_approved: 1,
      priority: 'ROUTINE',
      items: [],
      approvals: [],
    };
    transfersApi.getTransfers.mockResolvedValueOnce([
      { ...base, id: 't-app', transfer_number: 'TRF-SUP-APP', status: 'SUPPLIER_APPROVED', status_display: 'Approved' },
      { ...base, id: 't-conf', transfer_number: 'TRF-REQ-CONF', status: 'REQUESTER_CONFIRMED', status_display: 'Confirmed' },
      { ...base, id: 't-pkg', transfer_number: 'TRF-PKG', status: 'PACKAGED', status_display: 'Packaged' },
    ]);

    render(<TransferTrackingPage />);
    expect(await screen.findByText('TRF-SUP-APP')).toBeInTheDocument();
    // Package Units appears ONLY once (for REQUESTER_CONFIRMED, not SUPPLIER_APPROVED)
    expect(screen.getAllByRole('button', { name: /Package Units/i })).toHaveLength(1);
    // Dispatch Shipment appears ONLY once (for PACKAGED, not REQUESTER_CONFIRMED)
    expect(screen.getAllByRole('button', { name: /Dispatch Shipment/i })).toHaveLength(1);
  });

  it('DonorPortalPage surfaces API failure loudly and shows Unavailable instead of false Deferred', async () => {
    authState.current = { user: { role: 'DONOR' } };
    donorsApi.getCamps.mockResolvedValueOnce([]);
    donorsApi.getAppointments.mockResolvedValueOnce([]);
    donorsApi.getMyDonorNotifications.mockResolvedValueOnce({ results: [] });
    donorsApi.getMyDonorProfile.mockResolvedValueOnce({
      blood_group_display: 'O+',
      total_donations: 2,
      eligibility_reason: 'Eligible',
    });
    donorsApi.getMyEligibility.mockRejectedValueOnce(new Error('Service timeout'));
    donorsApi.getMyDonationHistory.mockResolvedValueOnce({ results: [] });
    donorsApi.getMyScreenings.mockRejectedValueOnce(new Error('500 internal error'));

    render(<DonorPortalPage />);
    expect(await screen.findByText('Unavailable')).toBeInTheDocument();
    expect(screen.queryByText('Deferred')).not.toBeInTheDocument();
    expect(screen.getByText(/eligibility \(Service timeout\)/i)).toBeInTheDocument();
    expect(screen.getByText(/screenings \(500 internal error\)/i)).toBeInTheDocument();
  });
});
