import { FormEvent, useState } from "react";
import { Link } from "@tanstack/react-router";
import { ApiClientError } from "../../lib/api";
import { useAuth } from "./AuthProvider";

export function LoginPage() {
  const {
    status,
    isAuthenticated,
    devLogin,
    isLoading,
    loginWithEmail,
    registerWithEmail,
  } = useAuth();
  const [mode, setMode] = useState<"login" | "signup">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [name, setName] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [pendingVerification, setPendingVerification] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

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

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      if (mode === "signup") {
        const result = await registerWithEmail({ email, password, name: name || undefined });
        if (result.needsVerification) {
          setPendingVerification(result.email ?? email);
          setMode("login");
        }
      } else {
        await loginWithEmail({ email, password });
      }
    } catch (err) {
      const msg =
        err instanceof ApiClientError ? err.message : "Something went wrong. Try again.";
      setError(msg);
      if (err instanceof ApiClientError && err.code === "email_not_verified") {
        setPendingVerification(email);
      }
    } finally {
      setSubmitting(false);
    }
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
          Create an account with email, or connect Google / Microsoft for
          calendar sync.
        </p>
      </div>

      {status?.emailPasswordEnabled !== false && (
        <form onSubmit={(e) => void onSubmit(e)} className="space-y-4">
          <div className="flex gap-2 text-sm">
            <button
              type="button"
              onClick={() => {
                setMode("login");
                setError(null);
              }}
              className={
                mode === "login"
                  ? "font-medium text-[var(--color-ink)]"
                  : "text-[var(--color-ink-muted)]"
              }
            >
              Log in
            </button>
            <span className="text-[var(--color-ink-muted)]">·</span>
            <button
              type="button"
              onClick={() => {
                setMode("signup");
                setError(null);
              }}
              className={
                mode === "signup"
                  ? "font-medium text-[var(--color-ink)]"
                  : "text-[var(--color-ink-muted)]"
              }
            >
              Sign up
            </button>
          </div>

          {mode === "signup" && (
            <label className="block space-y-1.5 text-sm">
              <span className="text-[var(--color-ink-muted)]">Name</span>
              <input
                value={name}
                onChange={(e) => setName(e.target.value)}
                autoComplete="name"
                className="w-full rounded-xl border border-[var(--color-line)] bg-white px-3 py-2.5 text-[var(--color-ink)] outline-none focus:border-[var(--color-accent)]"
                placeholder="Alex"
              />
            </label>
          )}

          <label className="block space-y-1.5 text-sm">
            <span className="text-[var(--color-ink-muted)]">Email</span>
            <input
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              autoComplete="email"
              className="w-full rounded-xl border border-[var(--color-line)] bg-white px-3 py-2.5 text-[var(--color-ink)] outline-none focus:border-[var(--color-accent)]"
              placeholder="you@company.com"
            />
          </label>

          <label className="block space-y-1.5 text-sm">
            <span className="text-[var(--color-ink-muted)]">Password</span>
            <input
              type="password"
              required
              minLength={8}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              autoComplete={mode === "signup" ? "new-password" : "current-password"}
              className="w-full rounded-xl border border-[var(--color-line)] bg-white px-3 py-2.5 text-[var(--color-ink)] outline-none focus:border-[var(--color-accent)]"
              placeholder="At least 8 characters"
            />
          </label>

          {error && (
            <p className="rounded-xl border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800">
              {error}
            </p>
          )}

          {pendingVerification && (
            <div className="rounded-xl border border-[var(--color-line)] bg-white/80 px-3 py-3 text-sm">
              <p className="text-[var(--color-ink)]">
                Check <strong>{pendingVerification}</strong> for a verification link before signing in.
              </p>
              <Link to="/verify-email" search={{ email: pendingVerification }} className="text-[var(--color-accent)]">
                Resend verification email
              </Link>
            </div>
          )}

          <button
            type="submit"
            disabled={submitting}
            className="w-full rounded-full bg-[var(--color-accent)] px-5 py-3 text-sm font-medium text-white disabled:opacity-60"
          >
            {submitting
              ? "Working…"
              : mode === "signup"
                ? "Create account"
                : "Log in"}
          </button>
        </form>
      )}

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
