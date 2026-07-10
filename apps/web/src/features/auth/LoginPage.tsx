import { Link } from "@tanstack/react-router";
import { useAuth } from "./AuthProvider";

export function LoginPage() {
  const { status, isAuthenticated, devLogin, isLoading } = useAuth();

  if (isLoading) {
    return <p className="text-[var(--color-ink-muted)]">Loading…</p>;
  }

  if (isAuthenticated) {
    return (
      <div className="space-y-4">
        <h1 className="font-[family-name:var(--font-display)] text-4xl">
          You&apos;re signed in
        </h1>
        <Link
          to="/calendar"
          className="inline-flex rounded-full bg-[var(--color-accent)] px-5 py-2.5 text-sm font-medium text-white no-underline"
        >
          Open calendar
        </Link>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-lg space-y-8">
      <div className="space-y-3">
        <p className="text-sm font-medium uppercase tracking-[0.18em] text-[var(--color-accent)]">
          Sign in
        </p>
        <h1 className="font-[family-name:var(--font-display)] text-5xl leading-tight">
          Connect your calendar.
        </h1>
        <p className="text-[var(--color-ink-muted)]">
          Google OAuth grants calendar access for sync and scheduling. Without
          Google credentials configured, use demo login for local development.
        </p>
      </div>

      <div className="flex flex-col gap-3">
        {status?.googleConfigured ? (
          <a
            href="/api/v1/auth/google"
            className="inline-flex items-center justify-center rounded-full bg-[var(--color-ink)] px-5 py-3 text-sm font-medium text-white no-underline"
          >
            Continue with Google
          </a>
        ) : (
          <p className="rounded-xl border border-[var(--color-line)] bg-white/70 px-4 py-3 text-sm text-[var(--color-ink-muted)]">
            Google OAuth not configured. Add{" "}
            <code className="text-[var(--color-ink)]">GOOGLE_CLIENT_ID</code> and{" "}
            <code className="text-[var(--color-ink)]">GOOGLE_CLIENT_SECRET</code>{" "}
            to <code className="text-[var(--color-ink)]">.env</code>.
          </p>
        )}

        {status?.microsoftConfigured ? (
          <a
            href="/api/v1/auth/microsoft"
            className="inline-flex items-center justify-center rounded-full border border-[var(--color-line)] bg-white px-5 py-3 text-sm font-medium text-[var(--color-ink)] no-underline"
          >
            Continue with Microsoft
          </a>
        ) : null}

        {status?.devLoginEnabled && (
          <button
            type="button"
            onClick={() => void devLogin()}
            className="rounded-full border border-[var(--color-line)] bg-white px-5 py-3 text-sm font-medium text-[var(--color-ink)]"
          >
            Continue as demo user
          </button>
        )}
      </div>
    </div>
  );
}
