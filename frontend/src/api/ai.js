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
