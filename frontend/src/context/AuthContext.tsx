import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useState,
  type ReactNode,
} from "react";
import {
  clearStoredToken,
  demoLoginStudent,
  demoLoginTeacher,
  fetchMe,
  getStoredToken,
  loginUser,
  registerUser,
  setStoredToken,
  type AuthUser,
  type TokenResponse,
} from "../lib/api";

interface AuthContextValue {
  user: AuthUser | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<AuthUser>;
  register: (input: {
    name: string;
    email: string;
    password: string;
    role: "student" | "teacher";
    preferred_language?: string;
  }) => Promise<AuthUser>;
  loginDemoStudent: () => Promise<AuthUser>;
  loginDemoTeacher: () => Promise<AuthUser>;
  logout: () => void;
  refreshUser: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [loading, setLoading] = useState(true);

  const applySession = useCallback((res: TokenResponse): AuthUser => {
    setStoredToken(res.access_token);
    setUser(res.user);
    return res.user;
  }, []);

  const refreshUser = useCallback(async () => {
    const token = getStoredToken();
    if (!token) {
      setUser(null);
      setLoading(false);
      return;
    }
    try {
      const me = await fetchMe();
      setUser(me);
    } catch {
      clearStoredToken();
      setUser(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void refreshUser();
  }, [refreshUser]);

  const login = useCallback(
    async (email: string, password: string) => {
      const res = await loginUser({ email, password });
      return applySession(res);
    },
    [applySession]
  );

  const register = useCallback(
    async (input: {
      name: string;
      email: string;
      password: string;
      role: "student" | "teacher";
      preferred_language?: string;
    }) => {
      const res = await registerUser(input);
      return applySession(res);
    },
    [applySession]
  );

  const loginDemoStudent = useCallback(async () => {
    const res = await demoLoginStudent();
    return applySession(res);
  }, [applySession]);

  const loginDemoTeacher = useCallback(async () => {
    const res = await demoLoginTeacher();
    return applySession(res);
  }, [applySession]);

  const logout = useCallback(() => {
    clearStoredToken();
    setUser(null);
  }, []);

  return (
    <AuthContext.Provider
      value={{
        user,
        loading,
        login,
        register,
        loginDemoStudent,
        loginDemoTeacher,
        logout,
        refreshUser,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used inside an AuthProvider");
  }
  return ctx;
}
