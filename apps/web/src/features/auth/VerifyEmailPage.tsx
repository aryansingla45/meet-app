import { FormEvent, useState } from "react";
import { Link, useSearch } from "@tanstack/react-router";
import { ApiClientError, api } from "../../lib/api";

export function VerifyEmailPage() {
  const search = useSearch({ strict: false }) as { verified?: string; email?: string };
  const verified = search.verified === "1";
  const [email, setEmail] = useState(search.email || "");
  const [message, setMessage] = useState<string | null>(
    verified ? "Email verified. You can sign in now." : null,
  );
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  async function resend(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setMessage(null);
    setSubmitting(true);
    try {
      await api("/auth/resend-verification", {
        method: "POST",
        body: { email },
      });
      setMessage("If that account exists, we sent a new verification link.");
    } catch (err) {
      setError(
        err instanceof ApiClientError ? err.message : "Could not resend. Try again.",
      );
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="mx-auto max-w-lg space-y-6">
      <h1 className="font-[family-name:var(--font-display)] text-4xl">Verify email</h1>
      {verified ? (
        <p className="text-[var(--color-ink-muted)]">
          Your email is confirmed. Sign in to connect your calendar.
        </p>
      ) : (
        <p className="text-[var(--color-ink-muted)]">
          We sent a verification link when you signed up. Resend below if you need a new one.
        </p>
      )}
      {message && (
        <p className="rounded-xl border border-green-200 bg-green-50 px-3 py-2 text-sm text-green-900">
          {message}
        </p>
      )}
      {error && (
        <p className="rounded-xl border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800">
          {error}
        </p>
      )}
      <form onSubmit={(e) => void resend(e)} className="space-y-3">
        <label className="block space-y-1.5 text-sm">
          <span className="text-[var(--color-ink-muted)]">Email</span>
          <input
            type="email"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            className="w-full rounded-xl border border-[var(--color-line)] bg-white px-3 py-2.5"
          />
        </label>
        <button
          type="submit"
          disabled={submitting}
          className="rounded-full bg-[var(--color-accent)] px-5 py-2.5 text-sm font-medium text-white disabled:opacity-60"
        >
          {submitting ? "Sending…" : "Resend verification email"}
        </button>
      </form>
      <Link to="/login" className="text-sm text-[var(--color-accent)] no-underline">
        Back to sign in
      </Link>
    </div>
  );
}
