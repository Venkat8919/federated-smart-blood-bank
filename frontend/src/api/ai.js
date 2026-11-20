import { apiClient, safeApiCall } from "./client";
import { mockDemandPredictions, mockFederatedRounds, mockShapExplanation } from "./fixtures";

export const getDemandPredictions = async (params = {}) => {
  return safeApiCall(
    () => apiClient.get("/analytics/demand-prediction/", { params }),
    mockDemandPredictions
  );
};

export const getFederatedRounds = async (params = {}) => {
  return safeApiCall(
    () => apiClient.get("/analytics/federated-learning/", { params }),
    mockFederatedRounds
  );
};

export const getShapExplanation = async (params = {}) => {
  return safeApiCall(
    () => apiClient.get("/analytics/explainability/individual/", { params }),
    mockShapExplanation
  );
};

export const getShapIndividualExplanation = async (payload = {}) => {
  return safeApiCall(
    () => apiClient.post("/analytics/explainability/individual/", payload),
    mockShapExplanation
  );
};

export const getShapGlobalImportance = async (params = {}) => {
  return safeApiCall(
    () => apiClient.get("/analytics/explainability/global/", { params }),
    {
      horizon_day: params.horizon_day || 1,
      base_expected_demand: 3.63,
      top_features: mockShapExplanation.top_features || []
    }
  );
};

export const getShapPlotUrl = (plotType = "beeswarm") => {
  const baseURL = import.meta.env.VITE_API_URL || "/api/v1";
  return `${baseURL}/analytics/explainability/plots/${plotType}/`;
};

export const triggerInventoryMonitor = async (payload = {}) => {
  return safeApiCall(
    () => apiClient.post("/analytics/inventory-monitor/run/", payload),
    {
      success: true,
      timestamp: new Date().toISOString(),
      quarantined_expired_units: 0,
      low_stock_alerts_created: 0,
      expiry_alerts_created: 0,
      predicted_shortage_alerts_created: 0,
      surplus_records_listed: 0,
      transfer_recommendations_computed: 0
    }
  );
};

export const getInventoryMonitorStatus = async (params = {}) => {
  return safeApiCall(
    () => apiClient.get("/analytics/inventory-monitor/status/", { params }),
    {
      timestamp: new Date().toISOString(),
      total_active_units: 0,
      low_stock_groups_count: 0,
      expiring_soon_count: 0,
      active_shortage_reports: 0,
      active_surplus_listings: 0,
      transfer_recommendations: []
    }
  );
};
