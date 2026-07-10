import { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { format, parseISO } from "date-fns";
import type { ParsedIntent, TimeSlot } from "@meet/shared";
import { api } from "../../lib/api";
import { useAuth } from "../auth/AuthProvider";
import { Link } from "@tanstack/react-router";

type ParseResponse = {
  meetingRequestId: string;
  intent: ParsedIntent;
  conflicts: Array<{
    id: string;
    title: string;
    startTime: string;
    endTime: string;
  }>;
  proposals: TimeSlot[];
};

export function SchedulePage() {
  const { isAuthenticated, user } = useAuth();
  const [text, setText] = useState(
    "Block 4 hours tomorrow for Q3 planning",
  );
  const [result, setResult] = useState<ParseResponse | null>(null);
  const [selectedSlot, setSelectedSlot] = useState<TimeSlot | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  const parseMutation = useMutation({
    mutationFn: () =>
      api<ParseResponse>("/scheduling/parse-request", {
        body: { text, timezone: user?.timezone },
      }),
    onSuccess: (data) => {
      setResult(data);
      setMessage(null);
      if (data.intent.startTime && data.intent.endTime && data.conflicts.length === 0) {
        setSelectedSlot({
          startTime: data.intent.startTime,
          endTime: data.intent.endTime,
          score: 1,
        });
      } else if (data.proposals[0]) {
        setSelectedSlot(data.proposals[0]);
      } else {
        setSelectedSlot(null);
      }
    },
  });

  const confirmMutation = useMutation({
    mutationFn: async () => {
      if (!result || !selectedSlot) throw new Error("Nothing to confirm");
      const idempotencyKey = crypto.randomUUID();
      return api("/scheduling/confirm", {
        body: {
          meetingRequestId: result.meetingRequestId,
          title:
            result.intent.title ??
            (result.intent.intent === "focus_block"
              ? "Focus Block"
              : "Meeting"),
          startTime: selectedSlot.startTime,
          endTime: selectedSlot.endTime,
          attendees: result.intent.attendees,
          isFocusBlock: result.intent.intent === "focus_block",
        },
        headers: { "Idempotency-Key": idempotencyKey },
      });
    },
    onSuccess: () => {
      setMessage("Meeting booked. Check your calendar.");
      setResult(null);
      setSelectedSlot(null);
    },
  });

  if (!isAuthenticated) {
    return (
      <div className="space-y-4">
        <h1 className="font-[family-name:var(--font-display)] text-4xl">
          Schedule
        </h1>
        <Link to="/login" className="text-[var(--color-accent)]">
          Sign in to schedule with natural language
        </Link>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-3xl space-y-8">
      <div className="space-y-3">
        <p className="text-sm font-medium uppercase tracking-[0.18em] text-[var(--color-accent)]">
          Natural language
        </p>
        <h1 className="font-[family-name:var(--font-display)] text-4xl md:text-5xl">
          Tell Meet what to book.
        </h1>
        <p className="text-[var(--color-ink-muted)]">
          Parse intent, detect conflicts, propose alternatives, then confirm.
        </p>
      </div>

      <form
        className="space-y-3"
        onSubmit={(e) => {
          e.preventDefault();
          parseMutation.mutate();
        }}
      >
        <textarea
          value={text}
          onChange={(e) => setText(e.target.value)}
          rows={3}
          className="w-full rounded-2xl border border-[var(--color-line)] bg-white px-4 py-3 text-base outline-none ring-[var(--color-accent)] focus:ring-2"
          placeholder='e.g. "Block 2 hours tomorrow morning for deep work"'
        />
        <button
          type="submit"
          disabled={parseMutation.isPending || !text.trim()}
          className="rounded-full bg-[var(--color-accent)] px-5 py-2.5 text-sm font-medium text-white disabled:opacity-60"
        >
          {parseMutation.isPending ? "Parsing…" : "Parse request"}
        </button>
      </form>

      {message && (
        <p className="rounded-xl bg-[var(--color-accent-soft)] px-4 py-3 text-sm text-[var(--color-accent)]">
          {message}{" "}
          <Link to="/calendar" className="underline">
            View calendar
          </Link>
        </p>
      )}

      {result && (
        <div className="space-y-5 rounded-2xl border border-[var(--color-line)] bg-white/90 p-5">
          <div className="flex flex-wrap gap-3 text-sm">
            <Badge label="Intent" value={result.intent.intent} />
            <Badge
              label="Confidence"
              value={`${Math.round(result.intent.confidence * 100)}%`}
            />
            {result.intent.durationMinutes && (
              <Badge
                label="Duration"
                value={`${result.intent.durationMinutes} min`}
              />
            )}
          </div>

          <div>
            <h2 className="mb-1 text-sm font-semibold uppercase tracking-wide text-[var(--color-ink-muted)]">
              Title
            </h2>
            <p className="text-lg">{result.intent.title ?? "Untitled"}</p>
            {result.intent.attendees.length > 0 && (
              <p className="mt-1 text-sm text-[var(--color-ink-muted)]">
                Attendees: {result.intent.attendees.join(", ")}
              </p>
            )}
          </div>

          {result.conflicts.length > 0 && (
            <div>
              <h2 className="mb-2 text-sm font-semibold text-[var(--color-warn)]">
                Conflicts detected
              </h2>
              <ul className="space-y-1 text-sm">
                {result.conflicts.map((c) => (
                  <li key={c.id}>
                    {c.title} · {format(parseISO(c.startTime), "EEE h:mm a")}–
                    {format(parseISO(c.endTime), "h:mm a")}
                  </li>
                ))}
              </ul>
            </div>
          )}

          {(result.proposals.length > 0 || selectedSlot) && (
            <div>
              <h2 className="mb-2 text-sm font-semibold uppercase tracking-wide text-[var(--color-ink-muted)]">
                Choose a time
              </h2>
              <div className="grid gap-2">
                {result.intent.startTime &&
                  result.intent.endTime &&
                  result.conflicts.length === 0 && (
                    <SlotButton
                      slot={{
                        startTime: result.intent.startTime,
                        endTime: result.intent.endTime,
                        score: 1,
                      }}
                      selected={
                        selectedSlot?.startTime === result.intent.startTime
                      }
                      label="Requested time"
                      onSelect={setSelectedSlot}
                    />
                  )}
                {result.proposals.map((slot) => (
                  <SlotButton
                    key={slot.startTime}
                    slot={slot}
                    selected={selectedSlot?.startTime === slot.startTime}
                    label={
                      slot.score && slot.score > 0.9
                        ? "Best fit"
                        : "Alternative"
                    }
                    onSelect={setSelectedSlot}
                  />
                ))}
              </div>
            </div>
          )}

          <button
            type="button"
            disabled={!selectedSlot || confirmMutation.isPending}
            onClick={() => confirmMutation.mutate()}
            className="rounded-full bg-[var(--color-ink)] px-5 py-2.5 text-sm font-medium text-white disabled:opacity-50"
          >
            {confirmMutation.isPending ? "Booking…" : "Confirm & book"}
          </button>
        </div>
      )}
    </div>
  );
}

function Badge({ label, value }: { label: string; value: string }) {
  return (
    <span className="rounded-full bg-[var(--color-accent-soft)] px-3 py-1 text-[var(--color-accent)]">
      <span className="opacity-70">{label}: </span>
      {value}
    </span>
  );
}

function SlotButton({
  slot,
  selected,
  label,
  onSelect,
}: {
  slot: TimeSlot;
  selected: boolean;
  label: string;
  onSelect: (slot: TimeSlot) => void;
}) {
  return (
    <button
      type="button"
      onClick={() => onSelect(slot)}
      className={`flex items-center justify-between rounded-xl border px-4 py-3 text-left text-sm ${
        selected
          ? "border-[var(--color-accent)] bg-[var(--color-accent-soft)]"
          : "border-[var(--color-line)] bg-white"
      }`}
    >
      <span>
        {format(parseISO(slot.startTime), "EEE, MMM d · h:mm a")} –{" "}
        {format(parseISO(slot.endTime), "h:mm a")}
      </span>
      <span className="text-[var(--color-ink-muted)]">{label}</span>
    </button>
  );
}
