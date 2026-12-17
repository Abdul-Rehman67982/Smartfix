import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { useQueryClient } from "@tanstack/react-query";

import type {
  AuthUserRead,
  LoginRequest,
} from "../../api/generated/models";
import { AUTH_SESSION_EXPIRED_EVENT } from "../../api/client/axios-instance";
import { setCsrfToken } from "../../api/client/csrf";
import { normalizeApiError } from "../../api/client/errors";
import { authenticate, endSession, restoreSession } from "./auth-api";
import { getAuthErrorMessage } from "./auth-errors";

type AuthState =
  | { status: "loading" }
  | { status: "unauthenticated" }
  | { status: "authenticated"; user: AuthUserRead }
  | { status: "error"; message: string };

interface AuthContextValue {
  status: AuthState["status"];
  user: AuthUserRead | null;
  errorMessage: string | null;
  login: (credentials: LoginRequest) => Promise<AuthUserRead>;
  logout: () => Promise<void>;
  retrySession: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

interface AuthProviderProps {
  children: ReactNode;
}

export function AuthProvider({ children }: AuthProviderProps) {
  const queryClient = useQueryClient();
  const [state, setState] = useState<AuthState>({ status: "loading" });
  const mounted = useRef(false);

  const retrySession = useCallback(async () => {
    setState({ status: "loading" });
    try {
      const user = await restoreSession();
      if (mounted.current) {
        setState(
          user
            ? { status: "authenticated", user }
            : { status: "unauthenticated" },
        );
      }
    } catch (error) {
      if (mounted.current) {
        setState({
          status: "error",
          message: getAuthErrorMessage(error, "session"),
        });
      }
    }
  }, [queryClient]);

  useEffect(() => {
    mounted.current = true;
    const handleExpiredSession = () => {
      setCsrfToken(null);
      queryClient.clear();
      setState({ status: "unauthenticated" });
    };

    window.addEventListener(
      AUTH_SESSION_EXPIRED_EVENT,
      handleExpiredSession,
    );
    void retrySession();

    return () => {
      mounted.current = false;
      window.removeEventListener(
        AUTH_SESSION_EXPIRED_EVENT,
        handleExpiredSession,
      );
    };
  }, [queryClient, retrySession]);

  const login = useCallback(async (credentials: LoginRequest) => {
    const user = await authenticate(credentials);
    queryClient.clear();
    if (mounted.current) {
      setState({ status: "authenticated", user });
    }
    return user;
  }, [queryClient]);

  const logout = useCallback(async () => {
    try {
      await endSession();
      queryClient.clear();
      if (mounted.current) {
        setState({ status: "unauthenticated" });
      }
    } catch (error) {
      const { status } = normalizeApiError(error);
      if ((status === 401 || status === 403) && mounted.current) {
        queryClient.clear();
        setState({ status: "unauthenticated" });
      }
      throw error;
    }
  }, [queryClient]);

  const value = useMemo<AuthContextValue>(
    () => ({
      status: state.status,
      user: state.status === "authenticated" ? state.user : null,
      errorMessage: state.status === "error" ? state.message : null,
      login,
      logout,
      retrySession,
    }),
    [state, login, logout, retrySession],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error("useAuth must be used within an AuthProvider.");
  }
  return context;
}
