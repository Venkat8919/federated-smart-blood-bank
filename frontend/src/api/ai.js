/**
 * Analytics, Demand Forecasting, Federated Learning & SHAP Explainability API.
 * Enforces JWT-authenticated plot fetching (blob URLs) and strict error propagation.
 */

import { apiClient, apiRequest, fetchAllPages } from './client';

export const getAnalyticsOverview = async (params = {}) => {
  return apiRequest(
    () => apiClient.get('/analytics/overview/', { params }),
    'Failed to load analytics overview.'
  );
};

export const getDemandPredictions = async (params = {}) => {
  return apiRequest(
    () => apiClient.get('/analytics/demand-prediction/', { params }),
    'Failed to load blood demand predictions.'
  );
};

export const getFederatedRounds = async (params = {}) => {
  return apiRequest(
    () => apiClient.get('/analytics/federated-learning/', { params }),
    'Failed to load federated learning status.'
  );
};

export const getFederatedLifecycle = async () => {
  return apiRequest(
    () => apiClient.get('/analytics/fl-models/lifecycle/'),
    'Failed to load federated model lifecycle history.'
  );
};

export const rollbackFederatedModel = async (target, modelType = 'lstm') => {
  return apiRequest(
    () => apiClient.post('/analytics/fl-models/rollback/', { target, model_type: modelType }),
    'Failed to roll back federated model checkpoint.'
  );
};

export const getFederatedEvaluation = async (params = {}) => {
  return apiRequest(
    () => apiClient.get('/analytics/fl-evaluation/', { params }),
    'Failed to load federated model evaluation metrics.'
  );
};

export const listFlConfigs = async () => {
  return fetchAllPages(
    '/analytics/fl-configs/',
    {},
    'Failed to load federated experiment configurations.'
  );
};

export const createFlConfig = async (payload) => {
  return apiRequest(
    () => apiClient.post('/analytics/fl-configs/', payload),
    'Failed to create federated experiment.'
  );
};

export const deleteFlConfig = async (id) => {
  return apiRequest(
    () => apiClient.delete(`/analytics/fl-configs/${id}/`),
    'Failed to delete federated experiment.'
  );
};

export const startFlExperiment = async (id, payload = {}) => {
  return apiRequest(
    () => apiClient.post(`/analytics/fl-configs/${id}/start/`, payload),
    'Failed to start federated experiment.'
  );
};

export const stopFlExperiment = async (id) => {
  return apiRequest(
    () => apiClient.post(`/analytics/fl-configs/${id}/stop/`),
    'Failed to stop federated experiment.'
  );
};

export const resumeFlExperiment = async (id, payload = {}) => {
  return apiRequest(
    () => apiClient.post(`/analytics/fl-configs/${id}/resume/`, payload),
    'Failed to resume federated experiment.'
  );
};

export const getFlExperimentLive = async (id) => {
  return apiRequest(
    () => apiClient.get(`/analytics/fl-configs/${id}/live/`),
    'Failed to fetch live federated experiment status.'
  );
};

export const getFlExperimentLogs = async (id, target = 'server', tail = 200) => {
  return apiRequest(
    () => apiClient.get(`/analytics/fl-configs/${id}/logs/`, { params: { target, tail } }),
    `Failed to load ${target} logs.`
  );
};

export const compareFlExperiments = async (ids = []) => {
  const params = ids.length ? { ids: ids.join(',') } : {};
  return apiRequest(
    () => apiClient.get('/analytics/fl-configs-compare/', { params }),
    'Failed to compare federated experiments.'
  );
};

export const activateFederatedModel = async (target, modelType = 'lstm') => {
  return apiRequest(
    () => apiClient.post('/analytics/fl-models/activate/', { target, model_type: modelType }),
    'Failed to activate federated model checkpoint.'
  );
};

export const getFlHeterogeneity = async (params = {}) => {
  return apiRequest(
    () => apiClient.get('/analytics/fl-heterogeneity/', { params }),
    'Failed to load client data heterogeneity metrics.'
  );
};

export const generateFlPartition = async (payload) => {
  return apiRequest(
    () => apiClient.post('/analytics/fl-heterogeneity/partition/', payload),
    'Failed to generate partitioned datasets.'
  );
};

export const listPersonalizedModels = async () => {
  return apiRequest(
    () => apiClient.get('/analytics/fl-personalized/'),
    'Failed to load personalized federated models.'
  );
};

export const trainPersonalizedModel = async (payload) => {
  return apiRequest(
    () => apiClient.post('/analytics/fl-personalized/train/', payload),
    'Failed to fine-tune personalized bank model.'
  );
};

export const listFederatedBanks = async () => {
  return apiRequest(
    () => apiClient.get('/analytics/fl-network/banks/'),
    'Failed to load federated bank identities.'
  );
};

export const registerFederatedBank = async (payload) => {
  return apiRequest(
    () => apiClient.post('/analytics/fl-network/banks/register/', payload),
    'Failed to register federated bank identity.'
  );
};

export const runFederatedBankAction = async (id, payload) => {
  return apiRequest(
    () => apiClient.post(`/analytics/fl-network/banks/${id}/action/`, payload),
    'Failed to update federated bank identity.'
  );
};

export const getShapExplanation = async (params = {}) => {
  return apiRequest(
    () => apiClient.get('/analytics/explainability/individual/', { params }),
    'Failed to load SHAP explanation.'
  );
};

export const getShapIndividualExplanation = async (payload = {}) => {
  return apiRequest(
    () => apiClient.post('/analytics/explainability/individual/', payload),
    'Failed to compute individual SHAP explanation.'
  );
};

export const getShapGlobalImportance = async (params = {}) => {
  return apiRequest(
    () => apiClient.get('/analytics/explainability/global/', { params }),
    'Failed to load global SHAP feature importance.'
  );
};

/**
 * Fetches protected SHAP plot PNG via Axios with Bearer JWT header
 * and returns a revocable object URL (never exposes private plots publicly).
 */
export const fetchShapPlotBlobUrl = async (plotType = 'beeswarm') => {
  try {
    const res = await apiClient.get(`/analytics/explainability/plots/${plotType}/`, {
      responseType: 'blob',
    });
    return URL.createObjectURL(res.data);
  } catch (err) {
    const status = err?.response?.status;
    const message =
      status === 401 || status === 403
        ? 'You are not authorized to view SHAP diagnostic plots.'
        : status === 404
        ? `SHAP plot '${plotType}' is not available on the server.`
        : 'Failed to load authenticated SHAP diagnostic plot.';
    const error = new Error(message);
    error.status = status;
    throw error;
  }
};

export const triggerInventoryMonitor = async (payload = {}) => {
  return apiRequest(
    () => apiClient.post('/analytics/inventory-monitor/run/', payload),
    'Failed to run inventory monitoring cycle.'
  );
};

export const getInventoryMonitorStatus = async (params = {}) => {
  return apiRequest(
    () => apiClient.get('/analytics/inventory-monitor/status/', { params }),
    'Failed to fetch inventory monitoring status.'
  );
};

export const getOperationalReport = async (reportType, params = {}) => {
  return apiRequest(
    () => apiClient.get(`/analytics/reports/${reportType}/`, { params }),
    `Failed to load ${reportType} report.`
  );
};

export const downloadOperationalReportCsv = async (reportType, params = {}) => {
  const res = await apiClient.get(`/analytics/reports/${reportType}/`, {
    params: { ...params, export: 'csv' },
    responseType: 'blob',
  });
  const blobUrl = URL.createObjectURL(res.data);
  const link = document.createElement('a');
  link.href = blobUrl;
  link.download = `smartbloodbank_${reportType}.csv`;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(blobUrl);
};
