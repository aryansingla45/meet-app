import { useCallback, useEffect, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { api } from "../../lib/api";
import { useAuth } from "../auth/AuthProvider";

type CoachStatus = {
  deepgram: boolean;
  model: string;
  rag: boolean;
  streamPath: string;
};

type TranscriptLine = {
  id: string;
  text: string;
  speaker: number | null;
  speakerLabel: string;
  isFinal: boolean;
  at: number;
};

type Suggestion = {
  id: string;
  question: string;
  answer: string;
  speakerLabel: string;
  sources: Array<{ content?: string; metadata?: { title?: string }; score?: number }>;
  pending?: boolean;
};

const TARGET_RATE = 16000;

function downsampleToPcm16(
  input: Float32Array,
  inputSampleRate: number,
  outRate: number,
): Int16Array {
  if (outRate === inputSampleRate) {
    const out = new Int16Array(input.length);
    for (let i = 0; i < input.length; i++) {
      const s = Math.max(-1, Math.min(1, input[i]!));
      out[i] = s < 0 ? s * 0x8000 : s * 0x7fff;
    }
    return out;
  }
  const ratio = inputSampleRate / outRate;
  const newLen = Math.floor(input.length / ratio);
  const out = new Int16Array(newLen);
  for (let i = 0; i < newLen; i++) {
    const start = Math.floor(i * ratio);
    const end = Math.floor((i + 1) * ratio);
    let sum = 0;
    let count = 0;
    for (let j = start; j < end && j < input.length; j++) {
      sum += input[j]!;
      count++;
    }
    const s = Math.max(-1, Math.min(1, count ? sum / count : 0));
    out[i] = s < 0 ? s * 0x8000 : s * 0x7fff;
  }
  return out;
}

export function CoachPage() {
  const { isAuthenticated } = useAuth();
  const [listening, setListening] = useState(false);
  const [status, setStatus] = useState(
    "Capture meeting audio (tab) + mic. Label yourself so only client questions get answers.",
  );
  const [lines, setLines] = useState<TranscriptLine[]>([]);
  const [suggestions, setSuggestions] = useState<Suggestion[]>([]);
  const [speakers, setSpeakers] = useState<number[]>([]);
  const [selfSpeakers, setSelfSpeakers] = useState<number[]>([]);
  const [speakerNames, setSpeakerNames] = useState<Record<string, string>>({});
  const [minimized, setMinimized] = useState(false);

  const wsRef = useRef<WebSocket | null>(null);
  const audioCtxRef = useRef<AudioContext | null>(null);
  const processorRef = useRef<ScriptProcessorNode | null>(null);
  const streamsRef = useRef<MediaStream[]>([]);
  const interimIdRef = useRef<string | null>(null);

  const coachStatus = useQuery({
    queryKey: ["coach-status"],
    enabled: isAuthenticated,
    queryFn: () => api<CoachStatus>("/coach/status"),
  });

  const stop = useCallback(() => {
    processorRef.current?.disconnect();
    processorRef.current = null;
    void audioCtxRef.current?.close();
    audioCtxRef.current = null;
    for (const s of streamsRef.current) {
      s.getTracks().forEach((t) => t.stop());
    }
    streamsRef.current = [];
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ type: "end" }));
      wsRef.current.close();
    }
    wsRef.current = null;
    setListening(false);
    setStatus("Stopped. Suggestions stay visible until you clear them.");
  }, []);

  useEffect(() => () => stop(), [stop]);

  function upsertSpeaker(sp: number | null) {
    if (sp == null || Number.isNaN(sp)) return;
    setSpeakers((prev) => (prev.includes(sp) ? prev : [...prev, sp].sort((a, b) => a - b)));
  }

  function labelSpeaker(sp: number, role: "self" | "client") {
    const name = role === "self" ? "You" : `Client ${sp}`;
    setSelfSpeakers((prev) =>
      role === "self" ? Array.from(new Set([...prev, sp])) : prev.filter((x) => x !== sp),
    );
    setSpeakerNames((prev) => ({ ...prev, [String(sp)]: name }));
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ type: "label", speaker: sp, role, name }));
    }
  }

  async function start() {
    if (!coachStatus.data?.deepgram) {
      setStatus("Set DEEPGRAM_API_KEY on the API, then refresh.");
      return;
    }

    setStatus("Choose the meeting tab/window (enable audio), then allow mic…");
    let display: MediaStream | null = null;
    try {
      display = await navigator.mediaDevices.getDisplayMedia({
        video: true,
        audio: true,
      });
    } catch {
      setStatus("Tab/window capture cancelled. You can still use mic-only.");
    }

    let mic: MediaStream | null = null;
    try {
      mic = await navigator.mediaDevices.getUserMedia({
        audio: {
          echoCancellation: true,
          noiseSuppression: true,
          channelCount: 1,
        },
        video: false,
      });
    } catch {
      if (!display?.getAudioTracks().length) {
        setStatus("Need mic or tab audio to coach.");
        display?.getTracks().forEach((t) => t.stop());
        return;
      }
    }

    // Drop video tracks — we only need audio from the share
    display?.getVideoTracks().forEach((t) => t.stop());

    const proto = window.location.protocol === "https:" ? "wss" : "ws";
    const ws = new WebSocket(`${proto}://${window.location.host}/api/v1/coach/stream`);
    ws.binaryType = "arraybuffer";
    wsRef.current = ws;

    await new Promise<void>((resolve, reject) => {
      ws.onopen = () => resolve();
      ws.onerror = () => reject(new Error("WebSocket failed"));
    });

    ws.onmessage = (ev) => {
      try {
        const msg = JSON.parse(String(ev.data)) as Record<string, unknown>;
        const type = String(msg.type || "");
        if (type === "transcript") {
          const text = String(msg.text || "");
          if (!text) return;
          const speaker = msg.speaker == null ? null : Number(msg.speaker);
          const speakerLabel = String(msg.speakerLabel || "Unknown");
          const isFinal = Boolean(msg.isFinal);
          upsertSpeaker(speaker);
          if (!isFinal) {
            const id = interimIdRef.current ?? crypto.randomUUID();
            interimIdRef.current = id;
            setLines((prev) => {
              const rest = prev.filter((l) => l.id !== id);
              return [
                ...rest,
                { id, text, speaker, speakerLabel, isFinal: false, at: Date.now() },
              ].slice(-80);
            });
          } else {
            interimIdRef.current = null;
            setLines((prev) =>
              [
                ...prev.filter((l) => l.isFinal),
                {
                  id: crypto.randomUUID(),
                  text,
                  speaker,
                  speakerLabel,
                  isFinal: true,
                  at: Date.now(),
                },
              ].slice(-80),
            );
          }
        } else if (type === "suggestion_pending") {
          const id = crypto.randomUUID();
          setSuggestions((prev) =>
            [
              {
                id,
                question: String(msg.question || ""),
                answer: "Looking up from your notes…",
                speakerLabel: String(msg.speakerLabel || "Client"),
                sources: [],
                pending: true,
              },
              ...prev,
            ].slice(0, 12),
          );
        } else if (type === "suggestion") {
          setSuggestions((prev) => {
            const withoutPending = prev.filter(
              (s) => !(s.pending && s.question === msg.question),
            );
            return [
              {
                id: crypto.randomUUID(),
                question: String(msg.question || ""),
                answer: String(msg.answer || ""),
                speakerLabel: String(msg.speakerLabel || "Client"),
                sources: (msg.sources as Suggestion["sources"]) || [],
                pending: false,
              },
              ...withoutPending,
            ].slice(0, 12);
          });
        } else if (type === "speaker_map") {
          const names = (msg.names as Record<string, string>) || {};
          setSpeakerNames(names);
          setSelfSpeakers(((msg.selfSpeakers as number[]) || []).map(Number));
        } else if (type === "error") {
          setStatus(String(msg.message || "Coach error"));
        } else if (type === "started") {
          setStatus("Listening — Deepgram diarizing speakers. Mark which is you.");
        }
      } catch {
        /* ignore */
      }
    };

    ws.send(
      JSON.stringify({
        type: "start",
        encoding: "linear16",
        sampleRate: TARGET_RATE,
        channels: 1,
        coachAll: false,
        selfSpeakers,
      }),
    );

    const ctx = new AudioContext();
    audioCtxRef.current = ctx;
    if (ctx.state === "suspended") await ctx.resume();

    const dest = ctx.createGain();
    dest.gain.value = 1;

    const collected: MediaStream[] = [];
    if (display?.getAudioTracks().length) {
      collected.push(display);
      const src = ctx.createMediaStreamSource(display);
      src.connect(dest);
    } else {
      display?.getTracks().forEach((t) => t.stop());
    }
    if (mic) {
      collected.push(mic);
      const src = ctx.createMediaStreamSource(mic);
      src.connect(dest);
    }
    streamsRef.current = collected;

    const processor = ctx.createScriptProcessor(4096, 1, 1);
    processorRef.current = processor;
    const mute = ctx.createGain();
    mute.gain.value = 0;
    dest.connect(processor);
    processor.connect(mute);
    mute.connect(ctx.destination);

    processor.onaudioprocess = (e) => {
      if (!wsRef.current || wsRef.current.readyState !== WebSocket.OPEN) return;
      const input = e.inputBuffer.getChannelData(0);
      const pcm = downsampleToPcm16(input, ctx.sampleRate, TARGET_RATE);
      wsRef.current.send(pcm.buffer.slice(pcm.byteOffset, pcm.byteOffset + pcm.byteLength));
    };

    setListening(true);
    setStatus(
      collected.length > 1
        ? "Capturing tab + mic (everyone). Label your speaker id when it appears."
        : "Capturing one audio source. Prefer Share tab + mic for full room.",
    );
  }

  if (!isAuthenticated) {
    return (
      <div className="space-y-4">
        <h1 className="font-[family-name:var(--font-display)] text-4xl">Live coach</h1>
        <p className="text-[var(--color-ink-muted)]">
          Sign in to run the multi-speaker sales overlay.
        </p>
        <Link to="/login" className="text-[var(--color-accent)]">
          Sign in
        </Link>
      </div>
    );
  }

  return (
    <div className="relative space-y-8">
      <section className="space-y-3">
        <p className="text-sm font-medium uppercase tracking-[0.18em] text-[var(--color-accent)]">
          Live sales coach
        </p>
        <h1 className="font-[family-name:var(--font-display)] text-4xl text-[var(--color-ink)] md:text-5xl">
          Overlay answers while clients talk
        </h1>
        <p className="max-w-2xl text-[var(--color-ink-muted)]">
          Captures meeting tab audio + your mic, streams to Deepgram with speaker
          diarization, and suggests answers from your notes when a client asks
          something you may not know. Only you see this panel.
        </p>
        <p className="text-sm text-[var(--color-ink-muted)]">{status}</p>
        <div className="flex flex-wrap gap-3">
          {!listening ? (
            <button
              type="button"
              onClick={() => void start()}
              className="rounded-full bg-[var(--color-accent)] px-5 py-2.5 text-sm font-medium text-white"
            >
              Start live coach
            </button>
          ) : (
            <button
              type="button"
              onClick={stop}
              className="rounded-full border border-[var(--color-line)] px-5 py-2.5 text-sm"
            >
              Stop
            </button>
          )}
          <button
            type="button"
            onClick={() => setSuggestions([])}
            className="rounded-full border border-[var(--color-line)] px-5 py-2.5 text-sm"
          >
            Clear suggestions
          </button>
          <Link
            to="/notes"
            className="rounded-full border border-[var(--color-line)] px-5 py-2.5 text-sm no-underline text-[var(--color-ink)]"
          >
            Manage knowledge
          </Link>
        </div>
        <p className="text-xs text-[var(--color-ink-muted)]">
          Deepgram: {coachStatus.data?.deepgram ? `on (${coachStatus.data.model})` : "off"} ·
          RAG: {coachStatus.data?.rag ? "on" : "context-only / needs OpenAI"}
        </p>
      </section>

      {speakers.length > 0 && (
        <section className="space-y-2">
          <h2 className="text-sm font-medium text-[var(--color-ink)]">Speakers</h2>
          <div className="flex flex-wrap gap-2">
            {speakers.map((sp) => {
              const isSelf = selfSpeakers.includes(sp);
              return (
                <div
                  key={sp}
                  className="flex items-center gap-2 rounded-full border border-[var(--color-line)] px-3 py-1.5 text-xs"
                >
                  <span>
                    {speakerNames[String(sp)] ?? `Speaker ${sp}`} ({sp})
                  </span>
                  <button
                    type="button"
                    className={`rounded-full px-2 py-0.5 ${
                      isSelf
                        ? "bg-[var(--color-accent)] text-white"
                        : "bg-[var(--color-surface-elevated)]"
                    }`}
                    onClick={() => labelSpeaker(sp, "self")}
                  >
                    Me
                  </button>
                  <button
                    type="button"
                    className={`rounded-full px-2 py-0.5 ${
                      !isSelf
                        ? "bg-[var(--color-ink)] text-white"
                        : "bg-[var(--color-surface-elevated)]"
                    }`}
                    onClick={() => labelSpeaker(sp, "client")}
                  >
                    Client
                  </button>
                </div>
              );
            })}
          </div>
        </section>
      )}

      <div className="grid gap-6 lg:grid-cols-2">
        <section className="space-y-3">
          <h2 className="font-[family-name:var(--font-display)] text-2xl">Live transcript</h2>
          <div className="max-h-[28rem] space-y-2 overflow-y-auto rounded-2xl border border-[var(--color-line)]/60 bg-[var(--color-surface-elevated)]/50 p-4">
            {lines.length === 0 && (
              <p className="text-sm text-[var(--color-ink-muted)]">Waiting for speech…</p>
            )}
            {lines.map((line) => (
              <p
                key={line.id}
                className={`text-sm leading-relaxed ${
                  line.isFinal ? "text-[var(--color-ink)]" : "italic text-[var(--color-ink-muted)]"
                }`}
              >
                <span className="font-medium text-[var(--color-accent)]">
                  {line.speakerLabel}:{" "}
                </span>
                {line.text}
              </p>
            ))}
          </div>
        </section>

        <section className="space-y-3">
          <h2 className="font-[family-name:var(--font-display)] text-2xl">Suggested answers</h2>
          <div className="max-h-[28rem] space-y-3 overflow-y-auto">
            {suggestions.length === 0 && (
              <p className="text-sm text-[var(--color-ink-muted)]">
                When a client asks a question, answers from your notes appear here.
              </p>
            )}
            {suggestions.map((s) => (
              <article
                key={s.id}
                className="rounded-2xl border border-[var(--color-line)]/70 bg-white/70 p-4 shadow-sm"
              >
                <p className="text-xs uppercase tracking-wide text-[var(--color-ink-muted)]">
                  {s.speakerLabel} asked
                </p>
                <p className="mt-1 text-sm font-medium text-[var(--color-ink)]">{s.question}</p>
                <p
                  className={`mt-2 text-sm leading-relaxed ${
                    s.pending ? "italic text-[var(--color-ink-muted)]" : "text-[var(--color-ink)]"
                  }`}
                >
                  {s.answer}
                </p>
              </article>
            ))}
          </div>
        </section>
      </div>

      {/* Floating overlay HUD — stays visible while scrolling */}
      {(listening || suggestions.length > 0) && (
        <div className="fixed bottom-4 right-4 z-50 w-[min(100vw-2rem,22rem)]">
          <div className="overflow-hidden rounded-2xl border border-[var(--color-line)] bg-[var(--color-surface-elevated)]/95 shadow-xl backdrop-blur-md">
            <div className="flex items-center justify-between border-b border-[var(--color-line)]/60 px-3 py-2">
              <span className="text-xs font-medium uppercase tracking-wide text-[var(--color-accent)]">
                Coach overlay {listening ? "· live" : ""}
              </span>
              <button
                type="button"
                className="text-xs text-[var(--color-ink-muted)]"
                onClick={() => setMinimized((m) => !m)}
              >
                {minimized ? "Expand" : "Minimize"}
              </button>
            </div>
            {!minimized && (
              <div className="max-h-64 space-y-2 overflow-y-auto p-3">
                {suggestions[0] ? (
                  <>
                    <p className="text-xs text-[var(--color-ink-muted)]">{suggestions[0].question}</p>
                    <p className="text-sm leading-snug text-[var(--color-ink)]">
                      {suggestions[0].answer}
                    </p>
                  </>
                ) : (
                  <p className="text-xs text-[var(--color-ink-muted)]">Listening for client questions…</p>
                )}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
