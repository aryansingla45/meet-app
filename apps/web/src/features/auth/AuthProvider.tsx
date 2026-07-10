import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../../lib/api";

export type AuthUser = {
  id: string;
  email: string;
  name: string | null;
  timezone: string;
  workHoursStart: string;
  workHoursEnd: string;
  avatarUrl?: string | null;
};

type MeResponse = {
  user: AuthUser;
  calendars: Array<{
    id: string;
    provider: string;
    name: string | null;
    isPrimary: boolean;
    lastSyncedAt: string | null;
    syncEnabled: boolean;
  }>;
  preferences: Record<string, unknown> | null;
};

type AuthStatus = {
  googleConfigured: boolean;
  microsoftConfigured: boolean;
  anthropicConfigured: boolean;
  openaiConfigured?: boolean;
  elevenLabsConfigured?: boolean;
  slackConfigured?: boolean;
  devLoginEnabled: boolean;
};

type AuthContextValue = {
  user: AuthUser | null;
  me: MeResponse | null;
  status: AuthStatus | undefined;
  isLoading: boolean;
  isAuthenticated: boolean;
  refresh: () => Promise<void>;
  logout: () => Promise<void>;
  devLogin: () => Promise<void>;
};

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient();
  const [bootstrapped, setBootstrapped] = useState(false);

  const statusQuery = useQuery({
    queryKey: ["auth-status"],
    queryFn: () => api<AuthStatus>("/auth/status"),
  });

  const meQuery = useQuery({
    queryKey: ["me"],
    queryFn: () => api<MeResponse>("/auth/me"),
    retry: false,
    enabled: bootstrapped,
  });

  useEffect(() => {
    setBootstrapped(true);
  }, []);

  const refresh = useCallback(async () => {
    await queryClient.invalidateQueries({ queryKey: ["me"] });
  }, [queryClient]);

  const logout = useCallback(async () => {
    await api("/auth/logout", { method: "POST" });
    queryClient.setQueryData(["me"], null);
    await queryClient.invalidateQueries({ queryKey: ["me"] });
  }, [queryClient]);

  const devLogin = useCallback(async () => {
    await api("/auth/dev-login", { method: "POST" });
    await queryClient.invalidateQueries({ queryKey: ["me"] });
  }, [queryClient]);

  const value = useMemo<AuthContextValue>(
    () => ({
      user: meQuery.data?.user ?? null,
      me: meQuery.data ?? null,
      status: statusQuery.data,
      isLoading: !bootstrapped || meQuery.isLoading || statusQuery.isLoading,
      isAuthenticated: Boolean(meQuery.data?.user),
      refresh,
      logout,
      devLogin,
    }),
    [
      meQuery.data,
      meQuery.isLoading,
      statusQuery.data,
      statusQuery.isLoading,
      bootstrapped,
      refresh,
      logout,
      devLogin,
    ],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used within AuthProvider");
  return ctx;
}
