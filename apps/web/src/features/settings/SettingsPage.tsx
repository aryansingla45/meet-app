import { useEffect, useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { api } from "../../lib/api";
import { useAuth } from "../auth/AuthProvider";
import { Link } from "@tanstack/react-router";

export function SettingsPage() {
  const { isAuthenticated, user, me, refresh, status } = useAuth();
  const [timezone, setTimezone] = useState("UTC");
  const [workHoursStart, setWorkHoursStart] = useState("09:00");
  const [workHoursEnd, setWorkHoursEnd] = useState("17:00");
  const [gap, setGap] = useState(15);
  const [saved, setSaved] = useState(false);

  useEffect(() => {
    if (!user) return;
    setTimezone(user.timezone);
    setWorkHoursStart(user.workHoursStart);
    setWorkHoursEnd(user.workHoursEnd);
    const prefs = me?.preferences as
      | { minMeetingGapMinutes?: number }
      | null
      | undefined;
    if (prefs?.minMeetingGapMinutes != null) {
      setGap(prefs.minMeetingGapMinutes);
    }
  }, [user, me]);

  const saveMutation = useMutation({
    mutationFn: async () => {
      await api("/users/me", {
        method: "PATCH",
        body: { timezone, workHoursStart, workHoursEnd },
      });
      await api("/users/me/preferences", {
        method: "PATCH",
        body: { minMeetingGapMinutes: gap },
      });
    },
    onSuccess: async () => {
      setSaved(true);
      await refresh();
      setTimeout(() => setSaved(false), 2000);
    },
  });

  if (!isAuthenticated) {
    return (
      <div className="space-y-4">
        <h1 className="font-[family-name:var(--font-display)] text-4xl">
          Settings
        </h1>
        <Link to="/login" className="text-[var(--color-accent)]">
          Sign in
        </Link>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-xl space-y-8">
      <div>
        <p className="text-sm font-medium uppercase tracking-[0.18em] text-[var(--color-accent)]">
          Preferences
        </p>
        <h1 className="font-[family-name:var(--font-display)] text-4xl">
          Settings
        </h1>
      </div>

      <section className="space-y-4 rounded-2xl border border-[var(--color-line)] bg-white/90 p-5">
        <h2 className="text-sm font-semibold uppercase tracking-wide text-[var(--color-ink-muted)]">
          Profile
        </h2>
        <p className="text-sm">
          {user?.name} · {user?.email}
        </p>
        <label className="block space-y-1 text-sm">
          <span className="text-[var(--color-ink-muted)]">Timezone</span>
          <input
            value={timezone}
            onChange={(e) => setTimezone(e.target.value)}
            className="w-full rounded-xl border border-[var(--color-line)] px-3 py-2"
            placeholder="America/New_York"
          />
        </label>
        <div className="grid grid-cols-2 gap-3">
          <label className="block space-y-1 text-sm">
            <span className="text-[var(--color-ink-muted)]">Work start</span>
            <input
              type="time"
              value={workHoursStart}
              onChange={(e) => setWorkHoursStart(e.target.value)}
              className="w-full rounded-xl border border-[var(--color-line)] px-3 py-2"
            />
          </label>
          <label className="block space-y-1 text-sm">
            <span className="text-[var(--color-ink-muted)]">Work end</span>
            <input
              type="time"
              value={workHoursEnd}
              onChange={(e) => setWorkHoursEnd(e.target.value)}
              className="w-full rounded-xl border border-[var(--color-line)] px-3 py-2"
            />
          </label>
        </div>
        <label className="block space-y-1 text-sm">
          <span className="text-[var(--color-ink-muted)]">
            Min gap between meetings (minutes)
          </span>
          <input
            type="number"
            min={0}
            max={120}
            value={gap}
            onChange={(e) => setGap(Number(e.target.value))}
            className="w-full rounded-xl border border-[var(--color-line)] px-3 py-2"
          />
        </label>
        <button
          type="button"
          onClick={() => saveMutation.mutate()}
          disabled={saveMutation.isPending}
          className="rounded-full bg-[var(--color-accent)] px-5 py-2.5 text-sm font-medium text-white"
        >
          {saveMutation.isPending ? "Saving…" : saved ? "Saved" : "Save"}
        </button>
      </section>

      <section className="space-y-3 rounded-2xl border border-[var(--color-line)] bg-white/90 p-5">
        <h2 className="text-sm font-semibold uppercase tracking-wide text-[var(--color-ink-muted)]">
          Integrations
        </h2>
        <p className="text-sm text-[var(--color-ink-muted)]">
          Google OAuth:{" "}
          {status?.googleConfigured ? "configured" : "not configured"}
        </p>
        <p className="text-sm text-[var(--color-ink-muted)]">
          Microsoft OAuth:{" "}
          {status?.microsoftConfigured ? "configured" : "not configured"}
        </p>
        <p className="text-sm text-[var(--color-ink-muted)]">
          Whisper STT:{" "}
          {status?.openaiConfigured ? "OpenAI configured" : "browser speech fallback"}
        </p>
        <p className="text-sm text-[var(--color-ink-muted)]">
          TTS:{" "}
          {status?.elevenLabsConfigured
            ? "ElevenLabs configured"
            : "browser speechSynthesis"}
        </p>
        <p className="text-sm text-[var(--color-ink-muted)]">
          Slack: {status?.slackConfigured ? "configured" : "dev-command only"}
        </p>
        <div className="flex flex-wrap gap-3 text-sm">
          {status?.googleConfigured && (
            <a href="/api/v1/auth/google" className="text-[var(--color-accent)]">
              Connect Google Calendar
            </a>
          )}
          {status?.microsoftConfigured && (
            <a
              href="/api/v1/auth/microsoft"
              className="text-[var(--color-accent)]"
            >
              Connect Outlook
            </a>
          )}
        </div>
        <ul className="space-y-2 text-sm">
          {me?.calendars.map((c) => (
            <li
              key={c.id}
              className="flex justify-between border-b border-[var(--color-line)]/60 py-2"
            >
              <span>
                {c.name ?? c.provider} {c.isPrimary ? "(primary)" : ""}
              </span>
              <span className="text-[var(--color-ink-muted)]">{c.provider}</span>
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}
