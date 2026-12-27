import React, { useState } from 'react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

import { Modal } from '../components/common/Modal';

const authState = { current: { user: { role: 'BANK_STAFF', blood_bank: 'b1' }, isSystemAdmin: false, isBankAdmin: false, isBankStaff: true, isHospitalStaff: false } };

vi.mock('../context/AuthContext', () => ({
  useAuth: () => authState.current,
}));

vi.mock('../api/inventory', () => ({
  getInventoryUnits: vi.fn().mockResolvedValue([]),
  getComponents: vi.fn().mockResolvedValue([{ id: 1, name: 'PRBC', code: 'PACKED_RED_BLOOD_CELLS' }]),
}));

vi.mock('../api/hospitals', () => ({
  getBloodBanks: vi.fn().mockResolvedValue([{ id: 'b1', name: 'Apex Bank' }]),
  getHospitals: vi.fn().mockResolvedValue([{ id: 'h1', name: 'General Hospital' }]),
  getStorageUnits: vi.fn().mockResolvedValue([]),
}));

vi.mock('../api/requisitions', () => ({
  getRequisitions: vi.fn().mockResolvedValue([]),
  createRequisition: vi.fn(),
  addItem: vi.fn(),
  allocateRequisitionUnit: vi.fn(),
  approveRequisition: vi.fn(),
  rejectRequisition: vi.fn(),
  dispatchRequisition: vi.fn(),
  completeRequisition: vi.fn(),
  cancelRequisition: vi.fn(),
  getRequisitionShortageRecommendations: vi.fn(),
}));

import * as requisitionsApi from '../api/requisitions';
import { BloodRequestsPage } from '../pages/BloodRequestsPage';

function ModalHarness() {
  const [open, setOpen] = useState(false);
  return (
    <div>
      <button onClick={() => setOpen(true)}>Open Dialog</button>
      <Modal isOpen={open} onClose={() => setOpen(false)} title="Safety Confirmation">
        <input aria-label="First field" />
        <button type="button" onClick={() => setOpen(false)}>Confirm</button>
      </Modal>
    </div>
  );
}

describe('Sprint 3 Accessibility & Atomicity Guards', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('Modal provides dialog ARIA semantics, closes on Escape, and restores trigger focus', async () => {
    const user = userEvent.setup();
    render(<ModalHarness />);

    const trigger = screen.getByRole('button', { name: 'Open Dialog' });
    trigger.focus();
    await user.click(trigger);

    const dialog = await screen.findByRole('dialog');
    expect(dialog).toHaveAttribute('aria-modal', 'true');
    expect(dialog).toHaveAccessibleName('Safety Confirmation');

    await user.keyboard('{Escape}');
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
    expect(trigger).toHaveFocus();
  });

  it('BloodRequestsPage cancels orphan requisition automatically when initial addItem fails', async () => {
    const user = userEvent.setup();
    requisitionsApi.createRequisition.mockResolvedValueOnce({
      id: 'req-orphan-1',
      requisition_number: 'REQ-ORPHAN-1',
    });
    requisitionsApi.addItem.mockRejectedValueOnce(new Error('Component invalid'));
    requisitionsApi.cancelRequisition.mockResolvedValueOnce({ status: 'CANCELLED' });

    render(<BloodRequestsPage />);
    await user.click(await screen.findByRole('button', { name: /Create Blood Request/i }));
    await user.type(screen.getByPlaceholderText('PT-ER-901'), 'PT-SAFE-1');
    await user.click(screen.getByRole('button', { name: /Submit Requisition/i }));

    await waitFor(() =>
      expect(requisitionsApi.cancelRequisition).toHaveBeenCalledWith(
        'req-orphan-1',
        expect.stringContaining('Auto-cancelled')
      )
    );
    const alerts = await screen.findAllByRole('alert');
    expect(alerts[0]).toHaveTextContent(/REQ-ORPHAN-1 cancelled/i);
  });
});
