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
    () => apiClient.get("/analytics/shap-explainability/", { params }),
    mockShapExplanation
  );
};
