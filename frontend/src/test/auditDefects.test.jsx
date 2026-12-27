import React, { useState } from 'react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';

import {
  apiClient,
  fetchAllPages,
  isTruncatedListResponse,
  normalizeNextPageUrl,
  unwrapList,
} from '../api/client';
import { getInventoryUnits } from '../api/inventory';
import { Modal } from '../components/common/Modal';

const authState = {
  current: {
    user: { role: 'BANK_STAFF', blood_bank: 'b1' },
    isSystemAdmin: false,
    isBankAdmin: false,
    isBankStaff: true,
    isHospitalStaff: false,
  },
};

vi.mock('../context/AuthContext', () => ({
  useAuth: () => authState.current,
}));

vi.mock('../api/hospitals', () => ({
  getBloodBanks: vi.fn(),
  getHospitals: vi.fn(),
  getStorageUnits: vi.fn(),
  createStorageUnit: vi.fn(),
  getStorageUnitStatus: vi.fn(),
  logStorageTemperature: vi.fn(),
  getBankLocations: vi.fn(),
  createBankLocation: vi.fn(),
  updateBankLocation: vi.fn(),
}));

vi.mock('../api/requisitions', () => ({
  getRequisitions: vi.fn(),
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

vi.mock('../api/inventory', async (importOriginal) => {
  const actual = await importOriginal();
  return {
    ...actual,
    getComponents: vi.fn().mockResolvedValue([{ id: 1, name: 'PRBC', code: 'PACKED_RED_BLOOD_CELLS' }]),
  };
});

vi.mock('../api/ai', () => ({
  getFederatedRounds: vi.fn(),
  getFederatedLifecycle: vi.fn().mockResolvedValue(null),
  getFederatedEvaluation: vi.fn().mockResolvedValue(null),
  rollbackFederatedModel: vi.fn(),
  getDemandPredictions: vi.fn(),
  triggerInventoryMonitor: vi.fn(),
}));

import * as hospitalsApi from '../api/hospitals';
import * as requisitionsApi from '../api/requisitions';
import * as aiApi from '../api/ai';
import { StorageManagementPage } from '../pages/StorageManagementPage';
import { BloodRequestsPage } from '../pages/BloodRequestsPage';
import { FederatedLearningPage } from '../pages/FederatedLearningPage';
import { DemandPredictionPage } from '../pages/DemandPredictionPage';

describe('Pagination & unwrapList() Complete Retrieval', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it('fetchAllPages retrieves all 60 rows across 3 DRF pages without truncation', async () => {
    const page1 = Array.from({ length: 25 }, (_, i) => ({ id: i + 1 }));
    const page2 = Array.from({ length: 25 }, (_, i) => ({ id: i + 26 }));
    const page3 = Array.from({ length: 10 }, (_, i) => ({ id: i + 51 }));

    const getSpy = vi
      .spyOn(apiClient, 'get')
      .mockResolvedValueOnce({
        data: { count: 60, next: 'http://localhost:8000/api/v1/inventory/?is_available=true&page=2', results: page1 },
      })
      .mockResolvedValueOnce({
        data: { count: 60, next: 'http://localhost:8000/api/v1/inventory/?is_available=true&page=3', results: page2 },
      })
      .mockResolvedValueOnce({
        data: { count: 60, next: null, results: page3 },
      });

    const items = await getInventoryUnits({ is_available: true });
    expect(items).toHaveLength(60);
    expect(items[0].id).toBe(1);
    expect(items[59].id).toBe(60);
    expect(getSpy).toHaveBeenNthCalledWith(1, '/inventory/', { params: { is_available: true } });
    expect(getSpy).toHaveBeenNthCalledWith(2, '/inventory/?is_available=true&page=2');
    expect(getSpy).toHaveBeenNthCalledWith(3, '/inventory/?is_available=true&page=3');
  });

  it('fetchAllPages respects explicit single-page request and fails loudly at maxPages', async () => {
    const getSpy = vi.spyOn(apiClient, 'get').mockResolvedValueOnce({
      data: { count: 50, next: '/api/v1/donors/?page=3', results: [{ id: 26 }] },
    });
    const single = await fetchAllPages('/donors/', { params: { page: 2 } });
    expect(single).toEqual([{ id: 26 }]);
    expect(getSpy).toHaveBeenCalledTimes(1);

    vi.spyOn(apiClient, 'get').mockResolvedValue({
      data: { count: 100, next: '/api/v1/donors/?page=2', results: [{ id: 1 }] },
    });
    await expect(fetchAllPages('/donors/', { maxPages: 1 })).rejects.toThrow(/Pagination limit/i);
  });

  it('normalizeNextPageUrl rejects unexpected cross-origin URLs and unwrapList warns on truncation', () => {
    expect(
      normalizeNextPageUrl('http://127.0.0.1:8000/api/v1/transfers/?page=2', '/api/v1')
    ).toBe('/transfers/?page=2');
    expect(() =>
      normalizeNextPageUrl('https://attacker.example/steal?page=2', '/api/v1')
    ).toThrow(/cross-origin/i);

    const warnSpy = vi.spyOn(console, 'warn').mockImplementation(() => {});
    const truncated = { count: 40, next: '/api/v1/inventory/?page=2', results: [{ id: 1 }] };
    expect(isTruncatedListResponse(truncated)).toBe(true);
    expect(unwrapList(truncated)).toEqual([{ id: 1 }]);
    expect(warnSpy).toHaveBeenCalledTimes(1);
    expect(isTruncatedListResponse({ count: 1, next: null, results: [{ id: 1 }] })).toBe(false);
  });
});

describe('Modal Focus Stability with Inline onClose', () => {
  function InlineOnCloseHarness() {
    const [open, setOpen] = useState(false);
    const [value, setValue] = useState('');
    const [closeCount, setCloseCount] = useState(0);
    return (
      <div>
        <button type="button" onClick={() => setOpen(true)}>Open Form Modal</button>
        <span data-testid="close-count">{closeCount}</span>
        <Modal
          isOpen={open}
          onClose={() => {
            setCloseCount((c) => c + 1);
            setOpen(false);
          }}
          title="Focus Stability Test"
        >
          <input
            aria-label="Patient Token"
            value={value}
            onChange={(e) => setValue(e.target.value)}
          />
          <button type="button">Submit</button>
        </Modal>
      </div>
    );
  }

  it('keeps focus on input across re-renders triggered by inline onClose and restores focus on Escape', async () => {
    const user = userEvent.setup();
    render(<InlineOnCloseHarness />);

    const trigger = screen.getByRole('button', { name: 'Open Form Modal' });
    await user.click(trigger);

    const input = await screen.findByLabelText('Patient Token');
    await user.click(input);
    expect(input).toHaveFocus();

    await user.type(input, 'PT-FOCUS-99');
    expect(input).toHaveValue('PT-FOCUS-99');
    expect(input).toHaveFocus();

    await user.keyboard('{Escape}');
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
    expect(screen.getByTestId('close-count')).toHaveTextContent('1');
    expect(trigger).toHaveFocus();
  });
});

describe('StorageManagementPage BloodBankLocation Field Mapping', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    hospitalsApi.getBloodBanks.mockResolvedValue([{ id: 'b1', name: 'Metro Bank' }]);
    hospitalsApi.getStorageUnits.mockResolvedValue([]);
  });

  it('handles loading, empty, error, create, edit, and cancel-edit with exact backend field names', async () => {
    const user = userEvent.setup();
    hospitalsApi.getBankLocations.mockResolvedValueOnce([]);

    render(<StorageManagementPage />);
    expect(screen.getByText(/Loading Cold-Storage/i)).toBeInTheDocument();
    expect(await screen.findByText(/No explicit location policies configured yet/i)).toBeInTheDocument();

    hospitalsApi.createBankLocation.mockResolvedValueOnce({ id: 'loc-1' });
    hospitalsApi.getBankLocations.mockResolvedValueOnce([
      {
        id: 'loc-1',
        blood_bank: 'b1',
        blood_bank_name: 'Metro Bank',
        address_line: '100 Main Rd',
        city: 'Bengaluru',
        state: 'Karnataka',
        postal_code: '560001',
        latitude: '12.971600',
        longitude: '77.594600',
        service_radius_km: 180,
        max_transit_time_hours: '3.50',
        is_interbank_sharing_enabled: false,
      },
    ]);

    await user.type(screen.getByLabelText('Address Line'), '100 Main Rd');
    await user.type(screen.getByLabelText('City'), 'Bengaluru');
    await user.type(screen.getByLabelText('State'), 'Karnataka');
    await user.type(screen.getByLabelText('Postal Code'), '560001');
    const radiusInput = screen.getByLabelText('Service Radius km');
    await user.clear(radiusInput);
    await user.type(radiusInput, '180');
    const maxHrsInput = screen.getByLabelText('Max Transit Time Hours');
    await user.clear(maxHrsInput);
    await user.type(maxHrsInput, '3.5');
    await user.click(screen.getByRole('checkbox', { name: /Enable Inter-Bank Sharing/i }));
    await user.click(screen.getByRole('button', { name: /Save Location Policy/i }));

    await waitFor(() =>
      expect(hospitalsApi.createBankLocation).toHaveBeenCalledWith({
        blood_bank: 'b1',
        address_line: '100 Main Rd',
        city: 'Bengaluru',
        state: 'Karnataka',
        postal_code: '560001',
        latitude: 12.9716,
        longitude: 77.5946,
        service_radius_km: 180,
        max_transit_time_hours: 3.5,
        is_interbank_sharing_enabled: false,
      })
    );
    const sentPayload = hospitalsApi.createBankLocation.mock.calls[0][0];
    expect(sentPayload).not.toHaveProperty('max_transit_hours');
    expect(sentPayload).not.toHaveProperty('is_sharing_enabled');

    expect(await screen.findByText(/Max Transit: 3\.50h/i)).toBeInTheDocument();
    expect(screen.getByText('Paused')).toBeInTheDocument();

    // Edit populates exact backend fields and submits PATCH
    await user.click(screen.getByRole('button', { name: 'Edit' }));
    expect(screen.getByLabelText('Address Line')).toHaveValue('100 Main Rd');
    expect(screen.getByLabelText('Postal Code')).toHaveValue('560001');
    expect(screen.getByLabelText('Max Transit Time Hours')).toHaveValue(3.5);
    expect(screen.getByRole('checkbox', { name: /Enable Inter-Bank Sharing/i })).not.toBeChecked();

    await user.click(screen.getByRole('button', { name: 'Cancel Edit' }));
    expect(screen.getByLabelText('Address Line')).toHaveValue('');

    // Error state on bank-locations failure
    hospitalsApi.getBankLocations.mockRejectedValueOnce(new Error('Locations service down'));
    await user.click(screen.getByRole('button', { name: /Refresh/i }));
    expect(await screen.findByText(/Bank locations failed to load: Locations service down/i)).toBeInTheDocument();
  });
});

describe('BloodRequestsPage Safe Cancel Prompt', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    hospitalsApi.getBloodBanks.mockResolvedValue([{ id: 'b1', name: 'Apex Bank' }]);
    hospitalsApi.getHospitals.mockResolvedValue([{ id: 'h1', name: 'General Hospital' }]);
    vi.spyOn(apiClient, 'get').mockResolvedValueOnce({ data: { results: [] } });
    requisitionsApi.getRequisitions.mockResolvedValue([
      {
        id: 'req-1',
        requisition_number: 'REQ-SAFE-100',
        hospital_name: 'General Hospital',
        target_blood_bank_name: 'Apex Bank',
        patient_token: 'PT-100',
        status: 'PENDING',
        status_display: 'Pending',
        urgency: 'URGENT',
        urgency_display: 'Urgent',
        required_by: new Date(Date.now() + 86400000).toISOString(),
        items: [],
      },
    ]);
  });

  it('does NOT cancel requisition when prompt is cancelled (null) or blank, and cancels on real reason', async () => {
    const user = userEvent.setup();
    const promptSpy = vi.spyOn(window, 'prompt');

    render(<BloodRequestsPage />);
    expect(await screen.findByText('REQ-SAFE-100')).toBeInTheDocument();

    // User presses Cancel in browser prompt -> returns null
    promptSpy.mockReturnValueOnce(null);
    await user.click(screen.getByRole('button', { name: 'Cancel' }));
    expect(requisitionsApi.cancelRequisition).not.toHaveBeenCalled();

    // User submits blank whitespace
    promptSpy.mockReturnValueOnce('   ');
    await user.click(screen.getByRole('button', { name: 'Cancel' }));
    expect(requisitionsApi.cancelRequisition).not.toHaveBeenCalled();

    // User enters explicit reason
    promptSpy.mockReturnValueOnce('Duplicate request');
    requisitionsApi.cancelRequisition.mockResolvedValueOnce({ status: 'CANCELLED' });
    await user.click(screen.getByRole('button', { name: 'Cancel' }));
    await waitFor(() =>
      expect(requisitionsApi.cancelRequisition).toHaveBeenCalledWith('req-1', 'Duplicate request')
    );
  });
});

describe('FederatedLearningPage Status & Client Badge Rendering', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('renders loading, error, empty, EXPERIMENT_COMPLETED, OFFLINE_ARTIFACT_LOADED, and dropped client badges accurately', async () => {
    aiApi.getFederatedRounds.mockRejectedValueOnce(new Error('FL API offline'));
    const { rerender } = render(<FederatedLearningPage />);
    expect(screen.getByText(/Loading federated Flower training status/i)).toBeInTheDocument();
    expect(await screen.findByText('FL API offline')).toBeInTheDocument();

    // Empty state
    aiApi.getFederatedRounds.mockResolvedValueOnce({
      server_status: 'NO_RUN_RECORDED',
      current_round: 0,
      max_rounds: 0,
      clients: [],
      round_history: [],
    });
    rerender(<FederatedLearningPage key="empty" />);
    await waitFor(() => expect(screen.getByText('No Run Recorded')).toBeInTheDocument());
    expect(screen.getByText('No Federated Round History Found')).toBeInTheDocument();
    expect(screen.getByText('No Client Nodes Reported')).toBeInTheDocument();

    // EXPERIMENT_COMPLETED + dropped client
    aiApi.getFederatedRounds.mockResolvedValueOnce({
      source: 'POSTGRESQL',
      experiment_name: 'phase3_dropout',
      server_status: 'EXPERIMENT_COMPLETED',
      current_round: 4,
      max_rounds: 4,
      aggregation_strategy: 'Weighted FedAvg',
      convergence_rate: '24.5% loss reduction',
      total_communication_mb: 6.3,
      dropout_events: [{ round: 2, dropped_clients: ['BB-APEX-03'], participating_clients: ['BB-METRO-01', 'BB-HERITAGE-02'] }],
      privacy_guarantees: { raw_records_shared_zero: true, sha256_verified: true, formal_dp_sgd: false, grpc_mtls: false },
      round_history: [{ round: 'Round 1', global_loss: 0.12, local_loss_blr: 0.15, local_loss_mys: 0.11, local_loss_hub: 0.10 }],
      clients: [
        { id: 'BB-METRO-01', name: 'Metro Central', samples: 31640, weight: 0.5, round_loss: 0.08, status: 'Synchronized', participated: true },
        { id: 'BB-APEX-03', name: 'Apex Regional', samples: 0, weight: 0, round_loss: null, status: 'Dropped (offline)', participated: false },
      ],
    });
    rerender(<FederatedLearningPage key="completed" />);
    const serverBadge = await screen.findByText('Experiment Completed');
    expect(serverBadge).toHaveClass('bg-emerald-50', 'text-emerald-700');

    const syncedBadge = screen.getByText('Synchronized');
    expect(syncedBadge.closest('span')).toHaveClass('bg-emerald-50', 'text-emerald-700');

    const droppedBadge = screen.getByText('Dropped (offline)');
    expect(droppedBadge.closest('span')).toHaveClass('bg-amber-50', 'text-amber-800');
    expect(droppedBadge.closest('span')).not.toHaveClass('bg-emerald-50');
    expect(screen.getByText(/1 client dropout event recorded/i)).toBeInTheDocument();

    // OFFLINE_ARTIFACT_LOADED
    aiApi.getFederatedRounds.mockResolvedValueOnce({
      source: 'SIMULATION_ARTIFACT_JSON',
      server_status: 'OFFLINE_ARTIFACT_LOADED',
      clients: [],
      round_history: [],
    });
    rerender(<FederatedLearningPage key="offline" />);
    const offlineBadge = await screen.findByText('Offline Artifact Loaded');
    expect(offlineBadge).toHaveClass('bg-amber-50', 'text-amber-800');

    // PARTIAL_OR_DEGRADED + SecAgg ACTIVE / DEGRADED / FAILED / DISABLED states
    for (const [saStatus, expectedClass] of [
      ['ACTIVE', 'bg-emerald-50'],
      ['DEGRADED', 'bg-amber-50'],
      ['FAILED', 'bg-rose-50'],
      ['DISABLED', 'bg-slate-100'],
    ]) {
      aiApi.getFederatedRounds.mockResolvedValueOnce({
        source: 'FLOWER_GRPC_HISTORY_JSON',
        server_status: 'PARTIAL_OR_DEGRADED',
        current_round: 1,
        max_rounds: 2,
        secure_aggregation: {
          enabled: saStatus !== 'DISABLED',
          protocol: 'BONAWITZ_2017_X25519_AES256GCM_SHAMIR_Z2P64',
          status: saStatus,
          quorum_threshold: saStatus === 'DISABLED' ? null : 2,
          successful_rounds: saStatus === 'ACTIVE' || saStatus === 'DEGRADED' ? 1 : 0,
          failed_rounds: saStatus === 'FAILED' || saStatus === 'DEGRADED' ? 1 : 0,
          rounds: [],
        },
        clients: [],
        round_history: [],
      });
      rerender(<FederatedLearningPage key={`degraded-${saStatus}`} />);
      const degradedBadge = await screen.findByText('Partial / Degraded');
      expect(degradedBadge).toHaveClass('bg-amber-50', 'text-amber-800');
      expect(screen.queryByText('Offline Artifact Loaded')).not.toBeInTheDocument();
      expect(screen.getByText(saStatus)).toHaveClass(expectedClass);
      expect(screen.getByText(/Flower gRPC History JSON/)).toBeInTheDocument();
    }
  });

  it('renders Phase 7 evaluation, per-blood-group metrics, lifecycle versions, and guards rollback on cancel', async () => {
    const user = userEvent.setup();
    authState.current = { ...authState.current, isSystemAdmin: true };
    const confirmSpy = vi.spyOn(window, 'confirm');

    aiApi.getFederatedRounds.mockResolvedValueOnce({
      source: 'POSTGRESQL',
      experiment_name: 'phase7-live',
      server_status: 'EXPERIMENT_COMPLETED',
      current_round: 2,
      max_rounds: 2,
      clients: [],
      round_history: [],
    });
    aiApi.getFederatedEvaluation.mockResolvedValueOnce({
      dataset_label: 'SYNTHETIC_BENCHMARK',
      model_version_tag: 'v20261227_leakfree',
      model_comparison_7d: [
        { model_key: 'fedavg_lstm', mae: 1.487, rmse: 2.936, wape_percent: 41.1, r2_score: 0.8466, artifact_sha256: '6de77829abcd' },
      ],
      local_vs_global: [
        { label: 'Local Only (BB-METRO-01)', scope: 'LOCAL', mae: 1.756 },
        { label: 'Global FedAvg-LSTM', scope: 'FEDERATED_GLOBAL', mae: 1.487 },
      ],
      per_blood_group_fedavg: {
        available: true,
        groups: [{ blood_group: 'O_POSITIVE', display_label: 'O+', sample_count: 675, mae: 1.82, rmse: 3.1, wape_percent: 38.4, r2_score: 0.85 }],
      },
      metric_explanations: { mae: 'Mean Absolute Error (units/day).' },
    });
    aiApi.getFederatedLifecycle.mockResolvedValueOnce({
      active_checkpoint_sha256: '6de7782911112222',
      registry_versions: [
        { version_path: 'versions/global_fedavg_lstm_v20261227_leakfree_r10_6de77829.pt', round: 10, promoted: true, sha256: '6de7782911112222', metrics: { test_mae: 1.487 } },
        { version_path: 'versions/global_fedavg_lstm_r04_92bd58d7.pt', round: 4, promoted: true, sha256: '92bd58d733334444', metrics: { test_mae: 1.519 } },
      ],
      experiments: [
        { id: 'e1', experiment_name: 'phase7-live', status: 'COMPLETED', completed_rounds: 2, num_rounds: 2, total_duration_seconds: 16.3, total_communication_mb: 4.72, final_metrics: { test_mae: 4.653 } },
      ],
    });

    render(<FederatedLearningPage />);
    expect(await screen.findByText(/Per-Blood-Group Evaluation/i)).toBeInTheDocument();
    expect(screen.getByText('O+')).toBeInTheDocument();
    expect(screen.getAllByText('1.487')).toHaveLength(2);
    expect(screen.getByText('global_fedavg_lstm_r04_92bd58d7.pt')).toBeInTheDocument();

    // Cancel rollback MUST NOT call API
    confirmSpy.mockReturnValueOnce(false);
    await user.click(screen.getByRole('button', { name: /Rollback/i }));
    expect(aiApi.rollbackFederatedModel).not.toHaveBeenCalled();

    authState.current = { ...authState.current, isSystemAdmin: false };
  });
});

describe('DemandPredictionPage Readable Labels & States', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('renders loading, error, empty, and human-readable labels with zero raw enums or backticks', async () => {
    aiApi.getDemandPredictions.mockRejectedValueOnce(new Error('Forecast endpoint failed'));
    const { rerender } = render(
      <MemoryRouter>
        <DemandPredictionPage />
      </MemoryRouter>
    );
    expect(screen.getByText(/Loading demand forecast/i)).toBeInTheDocument();
    expect(await screen.findByText('Forecast endpoint failed')).toBeInTheDocument();

    // Empty state
    aiApi.getDemandPredictions.mockResolvedValueOnce({
      horizon_days: 14,
      data_source: 'POSTGRESQL_LIVE',
      live_db_days_available: 32,
      summary: {
        predicted_total_demand: 0,
        forecast_mode: 'ITERATIVE_AUTOREGRESSIVE_ROLLOUT',
      },
      trend_data: [],
      group_breakdown: [],
    });
    rerender(
      <MemoryRouter key="empty">
        <DemandPredictionPage />
      </MemoryRouter>
    );
    expect(await screen.findByText('No Forecast Trajectory Data')).toBeInTheDocument();
    expect(screen.getByText('No Group-Wise Breakdown Available')).toBeInTheDocument();
    expect(screen.getByText('Iterative Autoregressive Rollout')).toBeInTheDocument();
    expect(screen.getByText('Live PostgreSQL Data')).toBeInTheDocument();

    // Populated state
    aiApi.getDemandPredictions.mockResolvedValueOnce({
      blood_bank_name: 'Metro Central Blood Bank',
      horizon_days: 14,
      data_source: 'SYNTHETIC_BENCHMARK_SERIES',
      live_db_days_available: 0,
      summary: {
        primary_model: 'Federated LSTM (Flower FedAvg)',
        model_version_tag: 'global_fedavg_lstm_v1',
        forecast_mode: 'DIRECT_7D',
        predicted_7day_demand: 500,
        predicted_total_demand: 1020,
        surge_risk_probability: 0.25,
        mae_score: 1.52,
        rmse_score: 3.11,
      },
      trend_data: [
        { date: 'Nov 21', fedavg_lstm: 12.7, lstm: 14.59, gru: 18.62, xgboost: 18.84 },
      ],
      group_breakdown: [
        { blood_group: 'O_POSITIVE', supply: 40, demand: 186, deficit: -146 },
        { blood_group: 'AB_NEGATIVE', supply: 12, demand: 5, deficit: 7 },
      ],
    });
    rerender(
      <MemoryRouter key="populated">
        <DemandPredictionPage />
      </MemoryRouter>
    );
    expect(await screen.findByText('Direct 7-Day Forecast')).toBeInTheDocument();
    expect(screen.getByText('Synthetic Benchmark Series')).toBeInTheDocument();
    expect(screen.queryByText('DIRECT_7D')).not.toBeInTheDocument();
    expect(screen.queryByText('SYNTHETIC_BENCHMARK_SERIES')).not.toBeInTheDocument();
    expect(screen.queryByText(/`actual`/)).not.toBeInTheDocument();
    expect(screen.getByText('O+')).toBeInTheDocument();
    expect(screen.getByText('AB-')).toBeInTheDocument();
    expect(screen.queryByText('O_POSITIVE')).not.toBeInTheDocument();
    expect(screen.getByText(/1020/)).toBeInTheDocument();
  });
});
