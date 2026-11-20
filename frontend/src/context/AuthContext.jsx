import React, { createContext, useContext, useState, useEffect, useMemo } from "react";
import {
  loginUser,
  registerUser,
  getCurrentUserProfile,
  storeTokens,
  clearStoredTokens,
  getStoredTokens
} from "../api/auth";
import { mockUsers } from "../api/fixtures";
import { USER_ROLES } from "../utils/constants";

const AuthContext = createContext(null);

export const AuthProvider = ({ children }) => {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);
  const [authError, setAuthError] = useState(null);

  useEffect(() => {
    const initializeAuth = async () => {
      const tokens = getStoredTokens();
      if (tokens.access) {
        try {
          const profile = await getCurrentUserProfile();
          setUser(profile);
        } catch (err) {
          console.warn("Failed to load user profile with stored token, falling back to mock bank admin:", err);
          setUser(mockUsers.bank_admin);
        }
      } else {
        // Fallback default for seamless dev/testing experience if no session
        // Can be toggled or logged out by the user in UI
        setUser(mockUsers.bank_admin);
      }
      setLoading(false);
    };

    initializeAuth();
  }, []);

  const login = async (credentials) => {
    setLoading(true);
    setAuthError(null);
    try {
      const data = await loginUser(credentials);
      if (data.tokens) {
        storeTokens(data.tokens.access, data.tokens.refresh);
      }
      const profile = data.user || (await getCurrentUserProfile());
      setUser(profile);
      setLoading(false);
      return profile;
    } catch (err) {
      setLoading(false);
      const msg = err.response?.data?.detail || err.message || "Authentication failed";
      setAuthError(msg);
      throw new Error(msg);
    }
  };

  const register = async (userData) => {
    setLoading(true);
    setAuthError(null);
    try {
      const data = await registerUser(userData);
      if (data.tokens) {
        storeTokens(data.tokens.access, data.tokens.refresh);
      }
      const profile = data.user || (await getCurrentUserProfile());
      setUser(profile);
      setLoading(false);
      return profile;
    } catch (err) {
      setLoading(false);
      const msg = err.response?.data?.detail || err.message || "Registration failed";
      setAuthError(msg);
      throw new Error(msg);
    }
  };

  const logout = () => {
    clearStoredTokens();
    setUser(null);
  };

  const switchDemoRole = (roleKey) => {
    if (mockUsers[roleKey]) {
      setUser(mockUsers[roleKey]);
    }
  };

  const hasRole = (allowedRoles) => {
    if (!user || !user.role) return false;
    if (user.role === USER_ROLES.SYSTEM_ADMIN) return true; // Superuser bypass
    if (Array.isArray(allowedRoles)) {
      return allowedRoles.includes(user.role);
    }
    return user.role === allowedRoles;
  };

  const value = useMemo(() => ({
    user,
    loading,
    authError,
    login,
    register,
    logout,
    switchDemoRole,
    hasRole,
    isAuthenticated: !!user,
    isSystemAdmin: user?.role === USER_ROLES.SYSTEM_ADMIN,
    isBankAdmin: user?.role === USER_ROLES.BANK_ADMIN,
    isBankStaff: user?.role === USER_ROLES.BANK_STAFF,
    isHospitalStaff: user?.role === USER_ROLES.HOSPITAL_STAFF
  }), [user, loading, authError]);

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
};

export const useAuth = () => {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error("useAuth must be used within an AuthProvider");
  }
  return context;
};
