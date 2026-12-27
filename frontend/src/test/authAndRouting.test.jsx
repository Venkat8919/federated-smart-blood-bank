import React from 'react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, waitFor, act } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router-dom';

vi.mock('../api/auth', () => ({
  loginUser: vi.fn(),
  registerUser: vi.fn(),
  getCurrentUserProfile: vi.fn(),
  storeTokens: vi.fn((access, refresh) => {
    localStorage.setItem('access_token', access);
    localStorage.setItem('refresh_token', refresh);
  }),
  clearStoredTokens: vi.fn(() => {
    localStorage.removeItem('access_token');
    localStorage.removeItem('refresh_token');
  }),
  getStoredTokens: vi.fn(() => ({
    access: localStorage.getItem('access_token'),
    refresh: localStorage.getItem('refresh_token'),
  })),
  logoutUser: vi.fn().mockResolvedValue({}),
}));

import * as authApi from '../api/auth';
import { AuthProvider, useAuth } from '../context/AuthContext';
import { ProtectedRoute } from '../components/layout/ProtectedRoute';
import { Sidebar } from '../components/layout/Sidebar';

function AuthConsumer() {
  const { user, loading, authError, login, logout, isAuthenticated, hasRole } = useAuth();
  return (
    <div>
      <div data-testid="loading">{String(loading)}</div>
      <div data-testid="auth">{String(isAuthenticated)}</div>
      <div data-testid="user">{user?.username || 'none'}</div>
      <div data-testid="err">{authError || 'none'}</div>
      <div data-testid="admin-role">{String(hasRole(['SYSTEM_ADMIN']))}</div>
      <button onClick={() => login({ username: 'u', password: 'p' }).catch(() => {})}>DoLogin</button>
      <button onClick={() => logout()}>DoLogout</button>
    </div>
  );
}

describe('AuthContext, ProtectedRoute & Role-Based Navigation', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    localStorage.clear();
  });

  it('logs in, stores tokens, supports logout, and handles auth:logout expiration event', async () => {
    const user = userEvent.setup();
    authApi.loginUser.mockResolvedValueOnce({
      tokens: { access: 'acc-123', refresh: 'ref-456' },
      user: { username: 'sys_op', role: 'SYSTEM_ADMIN' },
    });

    render(
      <AuthProvider>
        <AuthConsumer />
      </AuthProvider>
    );

    await waitFor(() => expect(screen.getByTestId('loading')).toHaveTextContent('false'));
    expect(screen.getByTestId('auth')).toHaveTextContent('false');

    await user.click(screen.getByRole('button', { name: 'DoLogin' }));
    await waitFor(() => expect(screen.getByTestId('user')).toHaveTextContent('sys_op'));
    expect(localStorage.getItem('access_token')).toBe('acc-123');
    expect(localStorage.getItem('refresh_token')).toBe('ref-456');
    expect(screen.getByTestId('admin-role')).toHaveTextContent('true');

    // Simulate Axios interceptor dispatching auth:logout after token expiration
    await act(async () => {
      window.dispatchEvent(new Event('auth:logout'));
    });
    expect(screen.getByTestId('auth')).toHaveTextContent('false');
    expect(localStorage.getItem('access_token')).toBeNull();
  });

  it('clears invalid stored tokens on boot and exposes login errors loudly', async () => {
    const user = userEvent.setup();
    localStorage.setItem('access_token', 'expired-tok');
    authApi.getCurrentUserProfile.mockRejectedValueOnce(new Error('401 expired'));
    authApi.loginUser.mockRejectedValueOnce({
      response: { data: { detail: 'Invalid username or password.' } },
    });

    render(
      <AuthProvider>
        <AuthConsumer />
      </AuthProvider>
    );

    await waitFor(() => expect(screen.getByTestId('loading')).toHaveTextContent('false'));
    expect(authApi.clearStoredTokens).toHaveBeenCalled();
    expect(screen.getByTestId('auth')).toHaveTextContent('false');

    await user.click(screen.getByRole('button', { name: 'DoLogin' }));
    await waitFor(() =>
      expect(screen.getByTestId('err')).toHaveTextContent('Invalid username or password.')
    );
  });

  it('ProtectedRoute redirects unauthenticated users and blocks unauthorized roles with 403 UI', async () => {
    // Unauthenticated -> /login
    const { unmount } = render(
      <MemoryRouter initialEntries={['/secret']}>
        <AuthProvider>
          <Routes>
            <Route path="/login" element={<div>LoginScreen</div>} />
            <Route
              path="/secret"
              element={
                <ProtectedRoute allowedRoles={['BANK_STAFF']}>
                  <div>SecretPanel</div>
                </ProtectedRoute>
              }
            />
          </Routes>
        </AuthProvider>
      </MemoryRouter>
    );
    await waitFor(() => expect(screen.getByText('LoginScreen')).toBeInTheDocument());
    unmount();

    // Authenticated DONOR trying to access BANK_STAFF route -> 403 UI
    localStorage.setItem('access_token', 'donor-tok');
    authApi.getCurrentUserProfile.mockResolvedValueOnce({
      username: 'donor_maya',
      role: 'DONOR',
      role_display: 'Registered Blood Donor',
    });

    render(
      <MemoryRouter initialEntries={['/inventory']}>
        <AuthProvider>
          <Routes>
            <Route
              path="/inventory"
              element={
                <ProtectedRoute allowedRoles={['BANK_STAFF']}>
                  <div>UnitTable</div>
                </ProtectedRoute>
              }
            />
          </Routes>
        </AuthProvider>
      </MemoryRouter>
    );
    await waitFor(() => expect(screen.getByText(/403 Forbidden/i)).toBeInTheDocument());
    expect(screen.queryByText('UnitTable')).not.toBeInTheDocument();
  });

  it('Sidebar enforces role-based navigation links for DONOR, HOSPITAL_STAFF, BANK_STAFF, and BANK_ADMIN', async () => {
    const cases = [
      {
        role: 'DONOR',
        visible: ['Dashboard', 'Donor Portal', 'Blood Banks', 'Notifications'],
        hidden: ['Donor Management', 'Blood Inventory', 'Blood Requests', 'Inter-Bank Sharing', 'Admin Console'],
      },
      {
        role: 'HOSPITAL_STAFF',
        visible: ['Blood Inventory', 'Blood Requests', 'Reports & Exports'],
        hidden: ['Donor Management', 'Inter-Bank Sharing', 'Transfer Tracking', 'Federated Learning', 'Admin Console'],
      },
      {
        role: 'BANK_STAFF',
        visible: ['Blood Inventory', 'Blood Requests', 'Inter-Bank Sharing', 'Transfer Tracking', 'Demand Prediction'],
        hidden: ['Federated Learning', 'Admin Console'],
      },
      {
        role: 'BANK_ADMIN',
        visible: ['Blood Inventory', 'Inter-Bank Sharing', 'Federated Learning', 'Admin Console'],
        hidden: [],
      },
    ];

    for (const tc of cases) {
      localStorage.setItem('access_token', `tok-${tc.role}`);
      authApi.getCurrentUserProfile.mockResolvedValueOnce({
        username: `u_${tc.role}`,
        role: tc.role,
      });

      const { unmount } = render(
        <MemoryRouter>
          <AuthProvider>
            <Sidebar isOpen={true} onClose={() => {}} />
          </AuthProvider>
        </MemoryRouter>
      );

      for (const label of tc.visible) {
        expect(await screen.findByText(label)).toBeInTheDocument();
      }
      for (const label of tc.hidden) {
        expect(screen.queryByText(label)).not.toBeInTheDocument();
      }
      unmount();
    }
  });
});
