import type { ReactNode } from "react";
import { Link, useRouterState } from "@tanstack/react-router";
import { useAuth } from "../features/auth/AuthProvider";
import { NotificationBell } from "../features/notifications/NotificationBell";

const nav = [
  { to: "/", label: "Home" },
  { to: "/calendar", label: "Calendar" },
  { to: "/schedule", label: "Schedule" },
  { to: "/voice", label: "Voice" },
  { to: "/notes", label: "Notes" },
  { to: "/bots", label: "Bots" },
  { to: "/coach", label: "Coach" },
  { to: "/insights", label: "Insights" },
  { to: "/settings", label: "Settings" },
] as const;

export function AppShell({ children }: { children: ReactNode }) {
  const { isAuthenticated, user, logout } = useAuth();
  const pathname = useRouterState({ select: (s) => s.location.pathname });

  return (
    <div className="min-h-screen">
      <header className="border-b border-[var(--color-line)]/70 bg-[var(--color-surface-elevated)]/80 backdrop-blur-md">
        <div className="mx-auto flex max-w-6xl items-center justify-between gap-4 px-6 py-4">
          <Link to="/" className="no-underline">
            <span className="font-[family-name:var(--font-display)] text-3xl tracking-tight text-[var(--color-ink)]">
              Meet
            </span>
          </Link>
          <nav className="flex flex-wrap items-center gap-3 text-sm text-[var(--color-ink-muted)] md:gap-4">
            {nav.map((item) => (
              <Link
                key={item.to}
                to={item.to}
                className={`no-underline transition-colors ${
                  pathname === item.to
                    ? "font-medium text-[var(--color-ink)]"
                    : "hover:text-[var(--color-ink)]"
                }`}
              >
                {item.label}
              </Link>
            ))}
            <NotificationBell />
            {isAuthenticated ? (
              <button
                type="button"
                onClick={() => void logout()}
                className="rounded-full border border-[var(--color-line)] px-3 py-1 text-xs"
              >
                {user?.name?.split(" ")[0] ?? "Account"} · Log out
              </button>
            ) : (
              <Link
                to="/login"
                className="rounded-full bg-[var(--color-accent)] px-3 py-1 text-xs font-medium text-white no-underline"
              >
                Sign in
              </Link>
            )}
          </nav>
        </div>
      </header>
      <main className="mx-auto max-w-6xl px-6 py-10">{children}</main>
    </div>
  );
}
