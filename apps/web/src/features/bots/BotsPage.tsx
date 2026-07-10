import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { format, parseISO } from "date-fns";
import { Link } from "@tanstack/react-router";
import { api } from "../../lib/api";
import { useAuth } from "../auth/AuthProvider";

type BotSession = {
  id: string;
  status: string;
  platform: string;
  meetingUrl: string;
  meetingNoteId?: string | null;
  errorMessage?: string | null;
  createdAt?: string;
  transcript?: {
    fullText: string;
    segments?: Array<{ speaker: string; text: string; startMs: number; endMs: number }>;
  } | null;
};

type EventItem = {
  id: string;
  title: string;
  startTime: string;
  location?: string | null;
  description?: string | null;
};

const BOT_STATUS_LABEL: Record<string, string> = {
  queued: "Queued",
  joining: "Joining",
  waiting_admission: "Waiting for admission",
  connected: "Connected",
  recording: "Recording",
  transcribing: "Transcribing",
  summarizing: "Summarizing",
  completed: "Completed",
  done: "Completed",
  failed: "Failed",
  cancelled: "Cancelled",
};

function botStatusLabel(status: string) {
  return BOT_STATUS_LABEL[status] ?? status;
}

export function BotsPage() {
  const { isAuthenticated } = useAuth();
  const queryClient = useQueryClient();
  const [meetingUrl, setMeetingUrl] = useState("https://meet.google.com/demo-bot-room");
  const [eventId, setEventId] = useState("");
  const [selected, setSelected] = useState<BotSession | null>(null);
  const [askQ, setAskQ] = useState("What were the action items?");
  const [askAnswer, setAskAnswer] = useState<string | null>(null);

  const status = useQuery({
    queryKey: ["bots-status"],
    enabled: isAuthenticated,
    queryFn: () =>
      api<{
        managerEnabled: boolean;
        joinerEnabled: boolean;
        joinerMode: string;
      }>("/bots/status"),
  });

  const sessions = useQuery({
    queryKey: ["bot-sessions"],
    enabled: isAuthenticated,
    refetchInterval: 2500,
    queryFn: () => api<{ sessions: BotSession[] }>("/bots/sessions"),
  });

  const events = useQuery({
    queryKey: ["events-for-bots"],
    enabled: isAuthenticated,
    queryFn: async () => {
      const from = new Date();
      from.setDate(from.getDate() - 1);
      const to = new Date();
      to.setDate(to.getDate() + 14);
      return api<{ events: EventItem[] }>(
        `/events?from=${encodeURIComponent(from.toISOString())}&to=${encodeURIComponent(to.toISOString())}`,
      );
    },
  });

  const schedule = useMutation({
    mutationFn: () =>
      api<{ session: BotSession }>("/bots/sessions", {
        body: {
          meetingUrl: meetingUrl || undefined,
          eventId: eventId || undefined,
        },
      }),
    onSuccess: async (data) => {
      setSelected(data.session);
      await queryClient.invalidateQueries({ queryKey: ["bot-sessions"] });
    },
  });

  const cancel = useMutation({
    mutationFn: (id: string) =>
      api<{ session: BotSession }>(`/bots/sessions/${id}/cancel`, { method: "POST" }),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["bot-sessions"] });
    },
  });

  const askMeeting = useMutation({
    mutationFn: () => {
      if (!selected) throw new Error("No session");
      return api<{ answer: string; sources?: unknown[] }>(
        `/bots/sessions/${selected.id}/ask`,
        { body: { question: askQ } },
      );
    },
    onSuccess: (data) => setAskAnswer(data.answer),
  });

  useEffect(() => {
    if (!selected?.id || !sessions.data?.sessions) return;
    const latest = sessions.data.sessions.find((s) => s.id === selected.id);
    if (latest) setSelected(latest);
  }, [sessions.data, selected?.id]);

  if (!isAuthenticated) {
    return (
      <div className="space-y-4">
        <h1 className="font-[family-name:var(--font-display)] text-4xl">Meeting bots</h1>
        <Link to="/login" className="text-[var(--color-accent)]">
          Sign in
        </Link>
      </div>
    );
  }

  return (
    <div className="grid gap-10 lg:grid-cols-[1.05fr_0.95fr]">
      <section className="space-y-6">
        <div>
          <p className="text-sm font-medium uppercase tracking-[0.18em] text-[var(--color-accent)]">
            Wave 1 · Bot manager
          </p>
          <h1 className="font-[family-name:var(--font-display)] text-4xl">
            Send a bot to the meeting.
          </h1>
          <p className="mt-2 max-w-xl text-[var(--color-ink-muted)]">
            Mode: <strong>{status.data?.joinerMode ?? "…"}</strong>. Simulated joiner
            records a demo transcript and writes notes into RAG automatically.
          </p>
        </div>

        <div className="space-y-3 rounded-2xl border border-[var(--color-line)] bg-white/90 p-5">
          <label className="block text-sm">
            Meeting URL
            <input
              className="mt-1 w-full rounded-xl border border-[var(--color-line)] px-3 py-2"
              value={meetingUrl}
              onChange={(e) => setMeetingUrl(e.target.value)}
              placeholder="https://meet.google.com/…"
            />
          </label>

          <label className="block text-sm">
            Or attach calendar event
            <select
              className="mt-1 w-full rounded-xl border border-[var(--color-line)] px-3 py-2"
              value={eventId}
              onChange={(e) => setEventId(e.target.value)}
            >
              <option value="">None</option>
              {(events.data?.events ?? []).map((ev) => (
                <option key={ev.id} value={ev.id}>
                  {ev.title} · {format(parseISO(ev.startTime), "MMM d HH:mm")}
                </option>
              ))}
            </select>
          </label>

          <button
            type="button"
            className="rounded-full bg-[var(--color-accent)] px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
            disabled={schedule.isPending}
            onClick={() => schedule.mutate()}
          >
            {schedule.isPending ? "Queuing…" : "Send bot"}
          </button>
          {schedule.isError ? (
            <p className="text-sm text-red-700">{(schedule.error as Error).message}</p>
          ) : null}
        </div>

        <div className="space-y-3">
          <h2 className="text-lg font-medium">Sessions</h2>
          {(sessions.data?.sessions ?? []).length === 0 ? (
            <p className="text-sm text-[var(--color-ink-muted)]">No bot sessions yet.</p>
          ) : (
            <ul className="space-y-2">
              {(sessions.data?.sessions ?? []).map((s) => (
                <li key={s.id}>
                  <button
                    type="button"
                    className="w-full rounded-xl border border-[var(--color-line)] bg-white/80 px-4 py-3 text-left"
                    onClick={() => setSelected(s)}
                  >
                    <div className="flex items-center justify-between gap-3">
                      <span className="font-medium">{s.platform}</span>
                      <span className="text-xs uppercase tracking-wide text-[var(--color-ink-muted)]">
                        {botStatusLabel(s.status)}
                      </span>
                    </div>
                    <p className="mt-1 truncate text-sm text-[var(--color-ink-muted)]">
                      {s.meetingUrl}
                    </p>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
      </section>

      <section className="space-y-4 rounded-2xl border border-[var(--color-line)] bg-white/90 p-5">
        <h2 className="text-lg font-medium">Session detail</h2>
        {!selected ? (
          <p className="text-sm text-[var(--color-ink-muted)]">Select a session.</p>
        ) : (
          <div className="space-y-3 text-sm">
            <p>
              <span className="text-[var(--color-ink-muted)]">Status:</span>{" "}
              <strong>{botStatusLabel(selected.status)}</strong>
            </p>
            <p className="break-all">
              <span className="text-[var(--color-ink-muted)]">URL:</span> {selected.meetingUrl}
            </p>
            {selected.errorMessage ? (
              <p className="text-red-700">{selected.errorMessage}</p>
            ) : null}
            {selected.meetingNoteId ? (
              <p>
                Notes ready →{" "}
                <Link
                  to="/notes"
                  className="text-[var(--color-accent)]"
                >
                  open Notes
                </Link>{" "}
                <span className="text-[var(--color-ink-muted)]">
                  ({selected.meetingNoteId.slice(0, 8)}…)
                </span>
              </p>
            ) : null}
            {selected.transcript?.fullText ? (
              <pre className="max-h-80 overflow-auto whitespace-pre-wrap rounded-xl bg-[var(--color-surface)] p-3 text-xs">
                {selected.transcript.fullText}
              </pre>
            ) : (
              <p className="text-[var(--color-ink-muted)]">
                Transcript appears when the joiner finishes.
              </p>
            )}
            {(selected.transcript?.segments?.length ?? 0) > 0 ? (
              <div className="space-y-2">
                <h3 className="text-sm font-medium">Speakers</h3>
                <ul className="max-h-48 space-y-1 overflow-auto text-xs">
                  {selected.transcript!.segments!.map((seg, i) => (
                    <li key={`${seg.startMs}-${i}`}>
                      <strong>{seg.speaker}</strong>: {seg.text}
                    </li>
                  ))}
                </ul>
              </div>
            ) : null}
            {["completed", "done"].includes(selected.status) || selected.transcript?.fullText ? (
              <div className="space-y-2 border-t border-[var(--color-line)] pt-3">
                <h3 className="text-sm font-medium">Ask this meeting</h3>
                <textarea
                  className="w-full rounded-xl border border-[var(--color-line)] px-3 py-2 text-sm"
                  rows={2}
                  value={askQ}
                  onChange={(e) => setAskQ(e.target.value)}
                />
                <button
                  type="button"
                  className="rounded-full bg-[var(--color-ink)] px-3 py-1.5 text-xs font-medium text-white"
                  disabled={askMeeting.isPending}
                  onClick={() => askMeeting.mutate()}
                >
                  {askMeeting.isPending ? "Thinking…" : "Ask"}
                </button>
                {askAnswer ? (
                  <pre className="whitespace-pre-wrap rounded-xl bg-[var(--color-accent-soft)] p-3 text-xs">
                    {askAnswer}
                  </pre>
                ) : null}
              </div>
            ) : null}
            {["queued", "joining", "in_meeting", "recording", "processing"].includes(
              selected.status,
            ) ? (
              <button
                type="button"
                className="rounded-full border border-[var(--color-line)] px-3 py-1 text-xs"
                onClick={() => cancel.mutate(selected.id)}
              >
                Cancel bot
              </button>
            ) : null}
          </div>
        )}
      </section>
    </div>
  );
}
