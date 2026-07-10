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
  emailVerified?: boolean;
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
  emailPasswordEnabled?: boolean;
  emailVerificationRequired?: boolean;
  anthropicConfigured: boolean;
  openaiConfigured?: boolean;
  elevenLabsConfigured?: boolean;
  slackConfigured?: boolean;
  devLoginEnabled: boolean;
};

type EmailAuthInput = {
  email: string;
  password: string;
  name?: string;
  timezone?: string;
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
  loginWithEmail: (input: EmailAuthInput) => Promise<void>;
  registerWithEmail: (input: EmailAuthInput) => Promise<{ needsVerification?: boolean; email?: string }>;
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

  const loginWithEmail = useCallback(
    async (input: EmailAuthInput) => {
      await api("/auth/login", {
        method: "POST",
        body: {
          email: input.email,
          password: input.password,
        },
      });
      await queryClient.invalidateQueries({ queryKey: ["me"] });
    },
    [queryClient],
  );

  const registerWithEmail = useCallback(
    async (input: EmailAuthInput) => {
      const data = await api<{
        needsVerification?: boolean;
        email?: string;
        user?: AuthUser;
      }>("/auth/register", {
        method: "POST",
        body: {
          email: input.email,
          password: input.password,
          name: input.name,
          timezone: input.timezone ?? Intl.DateTimeFormat().resolvedOptions().timeZone,
        },
      });
      if (data.needsVerification) {
        return { needsVerification: true, email: data.email ?? input.email };
      }
      await queryClient.invalidateQueries({ queryKey: ["me"] });
      return {};
    },
    [queryClient],
  );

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
      loginWithEmail,
      registerWithEmail,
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
      loginWithEmail,
      registerWithEmail,
    ],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used within AuthProvider");
  return ctx;
}
