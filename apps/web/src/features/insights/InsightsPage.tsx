import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { format, parseISO } from "date-fns";
import { api } from "../../lib/api";
import { useAuth } from "../auth/AuthProvider";

type WeeklyInsights = {
  weekStart: string;
  weekEnd: string;
  current: {
    meetingHours: number;
    focusHours: number;
    eventCount: number;
    byDay: Record<string, number>;
    byType: { meetings: number; focus: number; aiCreated: number };
  };
  previous: {
    meetingHours: number;
    focusHours: number;
  };
  deltas: { meetingHours: number; focusHours: number };
  focusGoalHours: number;
  recommendation: string;
};

type MeetingRequestRow = {
  id: string;
  requestText: string;
  status: string;
  requestType: string | null;
  createdAt: string;
  createdEvent: {
    id: string;
    title: string;
    startTime: string;
  } | null;
};

export function InsightsPage() {
  const { isAuthenticated } = useAuth();

  const weekly = useQuery({
    queryKey: ["insights-weekly"],
    enabled: isAuthenticated,
    queryFn: () => api<WeeklyInsights>("/analytics/weekly"),
  });

  const history = useQuery({
    queryKey: ["meeting-requests"],
    enabled: isAuthenticated,
    queryFn: () =>
      api<{ requests: MeetingRequestRow[] }>("/analytics/meeting-requests"),
  });

  if (!isAuthenticated) {
    return (
      <div className="space-y-4">
        <h1 className="font-[family-name:var(--font-display)] text-4xl">
          Insights
        </h1>
        <Link to="/login" className="text-[var(--color-accent)]">
          Sign in
        </Link>
      </div>
    );
  }

  const days = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
  const maxDay = Math.max(
    1,
    ...days.map((d) => weekly.data?.current.byDay[d] ?? 0),
  );

  return (
    <div className="space-y-10">
      <div className="space-y-3">
        <p className="text-sm font-medium uppercase tracking-[0.18em] text-[var(--color-accent)]">
          Weekly insights
        </p>
        <h1 className="font-[family-name:var(--font-display)] text-4xl md:text-5xl">
          How your week looks
        </h1>
        {weekly.data && (
          <p className="text-[var(--color-ink-muted)]">
            {format(parseISO(weekly.data.weekStart), "MMM d")} –{" "}
            {format(parseISO(weekly.data.weekEnd), "MMM d")}
          </p>
        )}
      </div>

      {weekly.data && (
        <>
          <div className="grid gap-4 sm:grid-cols-3">
            <Stat
              label="Meeting hours"
              value={`${weekly.data.current.meetingHours}h`}
              delta={weekly.data.deltas.meetingHours}
            />
            <Stat
              label="Focus hours"
              value={`${weekly.data.current.focusHours}h`}
              delta={weekly.data.deltas.focusHours}
              hint={`Goal ${weekly.data.focusGoalHours}h`}
            />
            <Stat
              label="Events"
              value={String(weekly.data.current.eventCount)}
              hint={`${weekly.data.current.byType.aiCreated} AI-created`}
            />
          </div>

          <section className="rounded-2xl border border-[var(--color-line)] bg-white/90 p-5">
            <h2 className="mb-4 text-sm font-semibold uppercase tracking-wide text-[var(--color-ink-muted)]">
              Hours by day
            </h2>
            <div className="flex items-end gap-3 h-40">
              {days.map((day) => {
                const hours = weekly.data!.current.byDay[day] ?? 0;
                const height = `${Math.max(8, (hours / maxDay) * 100)}%`;
                return (
                  <div key={day} className="flex flex-1 flex-col items-center gap-2">
                    <div
                      className="w-full rounded-t-lg bg-[var(--color-accent)]/80"
                      style={{ height }}
                      title={`${hours.toFixed(1)}h`}
                    />
                    <span className="text-xs text-[var(--color-ink-muted)]">
                      {day}
                    </span>
                  </div>
                );
              })}
            </div>
          </section>

          <p className="rounded-2xl bg-[var(--color-accent-soft)] px-5 py-4 text-[var(--color-accent)]">
            {weekly.data.recommendation}
          </p>
        </>
      )}

      <section className="space-y-4">
        <h2 className="font-[family-name:var(--font-display)] text-3xl">
          Scheduling history
        </h2>
        <div className="overflow-hidden rounded-2xl border border-[var(--color-line)] bg-white/90">
          {(history.data?.requests.length ?? 0) === 0 && (
            <p className="p-5 text-sm text-[var(--color-ink-muted)]">
              No meeting requests yet. Try the Schedule page.
            </p>
          )}
          <ul className="divide-y divide-[var(--color-line)]/70">
            {history.data?.requests.map((r) => (
              <li key={r.id} className="px-5 py-4 text-sm">
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div>
                    <p className="font-medium text-[var(--color-ink)]">
                      {r.requestText}
                    </p>
                    <p className="mt-1 text-[var(--color-ink-muted)]">
                      {r.requestType ?? "unknown"} · {r.status}
                      {r.createdEvent
                        ? ` · → ${r.createdEvent.title}`
                        : ""}
                    </p>
                  </div>
                  <time className="text-xs text-[var(--color-ink-muted)]">
                    {format(parseISO(r.createdAt), "MMM d, h:mm a")}
                  </time>
                </div>
              </li>
            ))}
          </ul>
        </div>
      </section>
    </div>
  );
}

function Stat({
  label,
  value,
  delta,
  hint,
}: {
  label: string;
  value: string;
  delta?: number;
  hint?: string;
}) {
  return (
    <div className="rounded-2xl border border-[var(--color-line)] bg-white/90 p-5">
      <p className="text-xs uppercase tracking-wide text-[var(--color-ink-muted)]">
        {label}
      </p>
      <p className="mt-2 font-[family-name:var(--font-display)] text-4xl">
        {value}
      </p>
      {delta != null && (
        <p className="mt-1 text-xs text-[var(--color-ink-muted)]">
          {delta > 0 ? "↑" : delta < 0 ? "↓" : "→"} {Math.abs(delta)}h vs last
          week
        </p>
      )}
      {hint && (
        <p className="mt-1 text-xs text-[var(--color-ink-muted)]">{hint}</p>
      )}
    </div>
  );
}
