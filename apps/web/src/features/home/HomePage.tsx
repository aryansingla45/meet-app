import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import type { HealthResponse } from "@meet/shared";
import { useAuth } from "../auth/AuthProvider";

async function fetchHealth(): Promise<HealthResponse> {
  const res = await fetch("/api/v1/health");
  if (!res.ok) throw new Error(`Health check failed (${res.status})`);
  return res.json();
}

export function HomePage() {
  const { isAuthenticated, user } = useAuth();
  const health = useQuery({
    queryKey: ["health"],
    queryFn: fetchHealth,
    refetchInterval: 15_000,
  });

  return (
    <div className="grid gap-10 lg:grid-cols-[1.2fr_0.8fr] lg:items-end">
      <section className="space-y-5">
        <p className="text-sm font-medium uppercase tracking-[0.18em] text-[var(--color-accent)]">
          AI calendar assistant
        </p>
        <h1 className="font-[family-name:var(--font-display)] text-5xl leading-[1.05] text-[var(--color-ink)] md:text-6xl">
          {isAuthenticated
            ? `Welcome back, ${user?.name?.split(" ")[0] ?? "there"}.`
            : "Your calendar, finally on your side."}
        </h1>
        <p className="max-w-xl text-lg leading-relaxed text-[var(--color-ink-muted)]">
          Schedule in plain English, sync Google Calendar, and resolve conflicts
          before they land on your week.
        </p>
        <div className="flex flex-wrap gap-3">
          {isAuthenticated ? (
            <>
              <Link
                to="/schedule"
                className="rounded-full bg-[var(--color-accent)] px-5 py-2.5 text-sm font-medium text-white no-underline"
              >
                Schedule with AI
              </Link>
              <Link
                to="/calendar"
                className="rounded-full border border-[var(--color-line)] bg-white px-5 py-2.5 text-sm font-medium text-[var(--color-ink)] no-underline"
              >
                Open calendar
              </Link>
            </>
          ) : (
            <Link
              to="/login"
              className="rounded-full bg-[var(--color-accent)] px-5 py-2.5 text-sm font-medium text-white no-underline"
            >
              Get started
            </Link>
          )}
        </div>
      </section>

      <section className="rounded-2xl border border-[var(--color-line)] bg-[var(--color-surface-elevated)] p-6 shadow-[0_20px_50px_-30px_rgba(15,28,26,0.45)]">
        <h2 className="mb-4 text-sm font-semibold uppercase tracking-wider text-[var(--color-ink-muted)]">
          System status
        </h2>
        {health.isLoading && (
          <p className="text-[var(--color-ink-muted)]">Checking API…</p>
        )}
        {health.isError && (
          <p className="text-[var(--color-error)]">API unreachable.</p>
        )}
        {health.data && (
          <dl className="space-y-3 text-sm">
            <Row label="API" value={health.data.status} />
            <Row label="Database" value={health.data.checks?.database ?? "—"} />
            <Row label="Redis" value={health.data.checks?.redis ?? "—"} />
            <Row label="Version" value={health.data.version} />
          </dl>
        )}
      </section>
    </div>
  );
}

function Row({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-center justify-between border-b border-[var(--color-line)]/60 pb-2 last:border-0">
      <dt className="text-[var(--color-ink-muted)]">{label}</dt>
      <dd className="font-medium capitalize">{value}</dd>
    </div>
  );
}
