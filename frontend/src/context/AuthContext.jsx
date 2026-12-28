import React, { createContext, useContext, useState, useEffect, useMemo, useCallback } from "react";
import {
  loginUser,
  registerUser,
  getCurrentUserProfile,
  storeTokens,
  clearStoredTokens,
  getStoredTokens,
  logoutUser
} from "../api/auth";
import { extractApiError } from "../api/client";
import { USER_ROLES } from "../utils/constants";

const AuthContext = createContext(null);

export const AuthProvider = ({ children }) => {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);
  const [authError, setAuthError] = useState(null);

  const initAuth = useCallback(async () => {
    const tokens = getStoredTokens();
    if (tokens.access) {
      try {
        const profile = await getCurrentUserProfile();
        setUser(profile);
      } catch (err) {
        console.warn("Stored access token is invalid or expired. Resetting session:", err?.message || err);
        clearStoredTokens();
        setUser(null);
      }
    } else {
      // Unauthenticated visitor: user remains null
      setUser(null);
    }
    setLoading(false);
  }, []);

  useEffect(() => {
    initAuth();

    // Listen for auth:logout event dispatched by Axios interceptor when refresh fails
    const handleLogoutEvent = () => {
      clearStoredTokens();
      setUser(null);
    };

    window.addEventListener("auth:logout", handleLogoutEvent);
    return () => window.removeEventListener("auth:logout", handleLogoutEvent);
  }, [initAuth]);

  const login = async (credentials) => {
    setLoading(true);
    setAuthError(null);
    try {
      const data = await loginUser(credentials);
      if (!data?.tokens?.access) {
        throw new Error("Invalid server response: missing authentication token.");
      }
      storeTokens(data.tokens.access, data.tokens.refresh);
      const profile = data.user || (await getCurrentUserProfile());
      if (!profile) {
        throw new Error("Invalid server response: missing user profile.");
      }
      setUser(profile);
      setLoading(false);
      return profile;
    } catch (err) {
      setLoading(false);
      const msg = extractApiError(
        err,
        "Authentication failed. Please verify your credentials."
      );
      setAuthError(msg);
      const enriched = new Error(msg);
      enriched.status = err?.response?.status;
      enriched.response = err?.response;
      throw enriched;
    }
  };

  const register = async (userData) => {
    setLoading(true);
    setAuthError(null);
    try {
      const data = await registerUser(userData);
      if (!data?.tokens?.access) {
        throw new Error("Invalid server response: missing authentication token.");
      }
      storeTokens(data.tokens.access, data.tokens.refresh);
      const profile = data.user || (await getCurrentUserProfile());
      if (!profile) {
        throw new Error("Invalid server response: missing user profile.");
      }
      setUser(profile);
      setLoading(false);
      return profile;
    } catch (err) {
      setLoading(false);
      const msg = extractApiError(
        err,
        "Registration failed. Please check the provided information."
      );
      setAuthError(msg);
      const enriched = new Error(msg);
      enriched.status = err?.response?.status;
      enriched.response = err?.response;
      throw enriched;
    }
  };

  const logout = async () => {
    try {
      await logoutUser();
    } catch (err) {
      console.warn("Backend logout request encountered an issue:", err);
    } finally {
      clearStoredTokens();
      setUser(null);
    }
  };

  const hasRole = useCallback((allowedRoles) => {
    if (!user || !user.role) return false;
    // System Administrators bypass role checks
    if (
      user.role === USER_ROLES.SYSTEM_ADMIN ||
      user.role === "SUPER_ADMIN" ||
      user.is_superuser
    ) {
      return true;
    }
    if (Array.isArray(allowedRoles)) {
      return allowedRoles.includes(user.role);
    }
    return user.role === allowedRoles;
  }, [user]);

  const value = useMemo(() => ({
    user,
    loading,
    authError,
    login,
    register,
    logout,
    hasRole,
    isAuthenticated: Boolean(user),
    isSystemAdmin:
      user?.role === USER_ROLES.SYSTEM_ADMIN ||
      user?.role === "SUPER_ADMIN" ||
      Boolean(user?.is_superuser),
    isBankAdmin: user?.role === USER_ROLES.BANK_ADMIN,
    isBankStaff:
      user?.role === USER_ROLES.BANK_STAFF ||
      user?.role === "LAB_TECH",
    isHospitalStaff:
      user?.role === USER_ROLES.HOSPITAL_STAFF ||
      user?.role === "HOSPITAL_USER",
    isDonor: user?.role === USER_ROLES.DONOR,
  }), [user, loading, authError, hasRole]);

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
};

export const useAuth = () => {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error("useAuth must be used within an AuthProvider");
  }
  return context;
};
