/**
 * Analytics, Demand Forecasting, Federated Learning & SHAP Explainability API.
 * Enforces JWT-authenticated plot fetching (blob URLs) and strict error propagation.
 */

import { apiClient, apiRequest } from './client';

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
