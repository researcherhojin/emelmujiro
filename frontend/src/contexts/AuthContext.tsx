import React, {
  createContext,
  useContext,
  useState,
  useEffect,
  useCallback,
  useMemo,
  ReactNode,
} from 'react';
import { api } from '../services/api';
import i18n from '../i18n';

interface User {
  id: number;
  email: string;
  name: string;
  role?: string;
}

interface AuthContextType {
  user: User | null;
  isAuthenticated: boolean;
  loading: boolean;
  error: string | null;
  login: (email: string, password: string) => Promise<void>;
  logout: () => void;
  updateUser: (userData: Partial<User>) => void;
  clearError: () => void;
}

const AuthContext = createContext<AuthContextType | undefined>(undefined);

interface AuthProviderProps {
  children: ReactNode;
}

export const AuthProvider: React.FC<AuthProviderProps> = ({ children }) => {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Auth check on mount — inlined into the effect (previously a separate
  // `checkAuthStatus` const defined after this hook). The separate-const
  // form worked because the effect callback runs after the component body,
  // but it made `exhaustive-deps` analysis fragile and invited stale-closure
  // bugs if the function ever grew external dependencies. Inlining removes
  // the question entirely.
  useEffect(() => {
    let cancelled = false;

    const run = async () => {
      // Skip auth check if user has never logged in (no cookie hint).
      // httpOnly cookies aren't readable from JS, so we use a localStorage
      // flag that gets set on login and cleared on logout.
      if (!localStorage.getItem('auth_hint')) {
        setLoading(false);
        return;
      }
      try {
        const response = await api.getUser();
        // After-await cancelled checks ARE reachable: tests exercise both
        // the "unmount after resolve" and "unmount after reject" paths.
        if (cancelled) return;
        setUser(response.data);
      } catch {
        if (cancelled) return;
        setUser(null);
        localStorage.removeItem('auth_hint');
      }
      setLoading(false);
    };

    run();

    return () => {
      cancelled = true;
    };
  }, []);

  const login = useCallback(async (email: string, password: string) => {
    setLoading(true);
    setError(null);
    try {
      const response = await api.login(email, password);
      const { user: userData } = response.data;
      setUser(userData);
      localStorage.setItem('auth_hint', '1');
    } catch (err) {
      const error = err as Error & { userMessage?: string };
      setError(error.userMessage || error.message || i18n.t('auth.loginFailed'));
      throw err;
    } finally {
      setLoading(false);
    }
  }, []);

  const logout = useCallback(async () => {
    try {
      await api.logout();
    } catch {
      // Proceed with local logout even if server call fails
    }
    setUser(null);
    localStorage.removeItem('auth_hint');
  }, []);

  const updateUser = useCallback((userData: Partial<User>) => {
    setUser((prev) => (prev ? { ...prev, ...userData } : null));
  }, []);

  const clearError = useCallback(() => {
    setError(null);
  }, []);

  const value = useMemo<AuthContextType>(
    () => ({
      user,
      isAuthenticated: !!user,
      loading,
      error,
      login,
      logout,
      updateUser,
      clearError,
    }),
    [user, loading, error, login, logout, updateUser, clearError]
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
};

export const useAuth = () => {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error('useAuth must be used within an AuthProvider');
  }
  return context;
};
