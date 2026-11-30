import React from 'react';
import { MemoryRouter } from 'react-router';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { vi } from 'vitest';
import LoginPage from '../LoginPage';

const mockLogin = vi.fn();
const mockClearError = vi.fn();
const mockLocalizedNavigate = vi.fn();

let authState = {
  login: mockLogin,
  isAuthenticated: false,
  error: null as string | null,
  clearError: mockClearError,
};

vi.mock('../../../contexts/AuthContext', () => ({
  useAuth: () => authState,
}));

vi.mock('../../../hooks/useLocalizedPath', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../../../hooks/useLocalizedPath')>()),
  useLocalizedPath: () => ({
    localizedNavigate: mockLocalizedNavigate,
    localizedPath: (path: string) => path,
  }),
}));

describe('LoginPage', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    authState = {
      login: mockLogin,
      isAuthenticated: false,
      error: null,
      clearError: mockClearError,
    };
    mockLogin.mockResolvedValue(undefined);
  });

  const renderLoginPage = () =>
    render(
      <MemoryRouter initialEntries={['/login']}>
        <LoginPage />
      </MemoryRouter>
    );

  it('redirects and renders null when already authenticated', () => {
    authState.isAuthenticated = true;
    const { container } = renderLoginPage();
    expect(container.innerHTML).toBe('');
    expect(mockLocalizedNavigate).toHaveBeenCalledWith('/');
  });

  it('focuses email input on mount and ignores empty form submission', () => {
    renderLoginPage();
    const emailInput = screen.getByLabelText('auth.email');
    expect(document.activeElement).toBe(emailInput);

    const form = emailInput.closest('form')!;
    fireEvent.submit(form);
    expect(mockLogin).not.toHaveBeenCalled();
  });

  it('submits credentials and navigates home on success', async () => {
    renderLoginPage();
    fireEvent.change(screen.getByLabelText('auth.email'), {
      target: { value: 'admin@example.com' },
    });
    fireEvent.change(screen.getByLabelText('auth.password'), {
      target: { value: 'secret123' },
    });
    fireEvent.click(screen.getByRole('button', { name: /auth\.login/ }));

    await waitFor(() => {
      expect(mockLogin).toHaveBeenCalledWith('admin@example.com', 'secret123');
      expect(mockLocalizedNavigate).toHaveBeenCalledWith('/');
    });
  });

  it('shows error alert, clears error on input edits, and recovers from failed login', async () => {
    authState.error = 'Invalid credentials';
    mockLogin.mockRejectedValueOnce(new Error('Invalid credentials'));

    renderLoginPage();
    expect(screen.getByRole('alert')).toHaveTextContent('Invalid credentials');

    fireEvent.change(screen.getByLabelText('auth.email'), {
      target: { value: 'admin@example.com' },
    });
    fireEvent.change(screen.getByLabelText('auth.password'), {
      target: { value: 'wrong' },
    });
    expect(mockClearError).toHaveBeenCalledTimes(2);

    fireEvent.click(screen.getByRole('button', { name: /auth\.login/ }));

    await waitFor(() => {
      expect(mockLogin).toHaveBeenCalledWith('admin@example.com', 'wrong');
    });
    expect(mockLocalizedNavigate).not.toHaveBeenCalled();
    expect(screen.getByRole('button', { name: /auth\.login/ })).not.toBeDisabled();
  });
});
