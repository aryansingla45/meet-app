import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  addDays,
  eachDayOfInterval,
  endOfWeek,
  format,
  isSameDay,
  isSameMonth,
  parseISO,
  startOfWeek,
} from "date-fns";
import { api } from "../../lib/api";
import { useAuth } from "../auth/AuthProvider";
import { Link } from "@tanstack/react-router";

type EventItem = {
  id: string;
  title: string;
  startTime: string;
  endTime: string;
  isFocusBlock: boolean;
  createdByAi: boolean;
  location?: string | null;
};

export function CalendarPage() {
  const { isAuthenticated, me, refresh } = useAuth();
  const [anchor, setAnchor] = useState(new Date());
  const queryClient = useQueryClient();

  const range = useMemo(() => {
    const from = startOfWeek(anchor, { weekStartsOn: 1 });
    const to = endOfWeek(addDays(anchor, 7), { weekStartsOn: 1 });
    return { from, to };
  }, [anchor]);

  const days = useMemo(
    () =>
      eachDayOfInterval({
        start: startOfWeek(anchor, { weekStartsOn: 1 }),
        end: endOfWeek(anchor, { weekStartsOn: 1 }),
      }),
    [anchor],
  );

  const eventsQuery = useQuery({
    queryKey: ["events", range.from.toISOString(), range.to.toISOString()],
    enabled: isAuthenticated,
    queryFn: () =>
      api<{ events: EventItem[] }>(
        `/events?from=${encodeURIComponent(range.from.toISOString())}&to=${encodeURIComponent(range.to.toISOString())}`,
      ),
  });

  const syncMutation = useMutation({
    mutationFn: async (calendarId: string) =>
      api(`/calendars/${calendarId}/sync`, { method: "POST" }),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["events"] });
      await refresh();
    },
  });

  if (!isAuthenticated) {
    return (
      <div className="space-y-4">
        <h1 className="font-[family-name:var(--font-display)] text-4xl">
          Calendar
        </h1>
        <p className="text-[var(--color-ink-muted)]">
          Sign in to view your week.
        </p>
        <Link to="/login" className="text-[var(--color-accent)]">
          Go to login
        </Link>
      </div>
    );
  }

  const events = eventsQuery.data?.events ?? [];
  const primary = me?.calendars.find((c) => c.isPrimary) ?? me?.calendars[0];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="text-sm font-medium uppercase tracking-[0.18em] text-[var(--color-accent)]">
            Week view
          </p>
          <h1 className="font-[family-name:var(--font-display)] text-4xl md:text-5xl">
            {format(anchor, "MMMM yyyy")}
          </h1>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            className="rounded-full border border-[var(--color-line)] bg-white px-4 py-2 text-sm"
            onClick={() => setAnchor(addDays(anchor, -7))}
          >
            Previous
          </button>
          <button
            type="button"
            className="rounded-full border border-[var(--color-line)] bg-white px-4 py-2 text-sm"
            onClick={() => setAnchor(new Date())}
          >
            Today
          </button>
          <button
            type="button"
            className="rounded-full border border-[var(--color-line)] bg-white px-4 py-2 text-sm"
            onClick={() => setAnchor(addDays(anchor, 7))}
          >
            Next
          </button>
          {primary?.syncEnabled && primary.id && (
            <button
              type="button"
              disabled={syncMutation.isPending}
              className="rounded-full bg-[var(--color-accent)] px-4 py-2 text-sm font-medium text-white disabled:opacity-60"
              onClick={() => syncMutation.mutate(primary.id)}
            >
              {syncMutation.isPending ? "Syncing…" : "Sync Google"}
            </button>
          )}
        </div>
      </div>

      {primary && (
        <p className="text-sm text-[var(--color-ink-muted)]">
          {primary.name ?? "Calendar"} · last sync{" "}
          {primary.lastSyncedAt
            ? format(parseISO(primary.lastSyncedAt), "MMM d, h:mm a")
            : "never"}
        </p>
      )}

      <div className="grid grid-cols-1 gap-3 md:grid-cols-7">
        {days.map((day) => {
          const dayEvents = events.filter((e) =>
            isSameDay(parseISO(e.startTime), day),
          );
          return (
            <div
              key={day.toISOString()}
              className="min-h-40 rounded-2xl border border-[var(--color-line)] bg-white/80 p-3"
            >
              <div className="mb-3 flex items-baseline justify-between">
                <span className="text-xs uppercase tracking-wide text-[var(--color-ink-muted)]">
                  {format(day, "EEE")}
                </span>
                <span
                  className={`text-sm font-semibold ${
                    isSameMonth(day, anchor)
                      ? "text-[var(--color-ink)]"
                      : "text-[var(--color-ink-muted)]"
                  }`}
                >
                  {format(day, "d")}
                </span>
              </div>
              <div className="space-y-2">
                {dayEvents.length === 0 && (
                  <p className="text-xs text-[var(--color-ink-muted)]">Free</p>
                )}
                {dayEvents.map((event) => (
                  <div
                    key={event.id}
                    className={`rounded-lg px-2 py-1.5 text-xs ${
                      event.isFocusBlock
                        ? "bg-[var(--color-accent-soft)] text-[var(--color-accent)]"
                        : "bg-[var(--color-ink)] text-white"
                    }`}
                  >
                    <div className="font-medium leading-snug">{event.title}</div>
                    <div className="opacity-80">
                      {format(parseISO(event.startTime), "h:mm a")}
                      {event.createdByAi ? " · AI" : ""}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
