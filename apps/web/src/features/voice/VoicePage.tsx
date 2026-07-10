import { useEffect, useRef, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import type { ParsedIntent, TimeSlot } from "@meet/shared";
import { api } from "../../lib/api";
import { useAuth } from "../auth/AuthProvider";
import { Link } from "@tanstack/react-router";

type VoiceParseResult = {
  meetingRequestId: string;
  intent: ParsedIntent;
  conflicts: Array<{ id: string; title: string }>;
  proposals: TimeSlot[];
  confirmation: string;
};

type VoiceStatus = {
  whisper: boolean;
  streaming?: boolean;
  elevenLabs: boolean;
  browserFallback: boolean;
};

const VAD_THRESHOLD = 0.02;

export function VoicePage() {
  const { isAuthenticated, user } = useAuth();
  const [listening, setListening] = useState(false);
  const [transcript, setTranscript] = useState("");
  const [partial, setPartial] = useState("");
  const [mode, setMode] = useState<"schedule" | "notes">("schedule");
  const [status, setStatus] = useState("Tap the mic and speak a scheduling request.");
  const [notesAnswer, setNotesAnswer] = useState<string | null>(null);
  const [result, setResult] = useState<VoiceParseResult | null>(null);
  const recognitionRef = useRef<SpeechRecognition | null>(null);
  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const wsRef = useRef<WebSocket | null>(null);
  const audioCtxRef = useRef<AudioContext | null>(null);
  const speakingRef = useRef(false);

  const voiceStatus = useQuery({
    queryKey: ["voice-status"],
    enabled: isAuthenticated,
    queryFn: () => api<VoiceStatus>("/voice/status"),
  });

  useEffect(() => {
    return () => {
      recognitionRef.current?.stop();
      mediaRecorderRef.current?.stop();
      wsRef.current?.close();
      void audioCtxRef.current?.close();
    };
  }, []);

  const parseMutation = useMutation({
    mutationFn: (text: string) =>
      api<VoiceParseResult>("/voice/parse", {
        body: { text, timezone: user?.timezone },
      }),
    onSuccess: async (data) => {
      setResult(data);
      setStatus(data.confirmation);
      await speak(data.confirmation);
    },
  });

  const askNotes = useMutation({
    mutationFn: (text: string) =>
      api<{ answer: string }>("/notes/ask", { body: { question: text } }),
    onSuccess: async (data) => {
      setNotesAnswer(data.answer);
      setStatus("Answered from your notes.");
      await speak(data.answer.slice(0, 280));
    },
  });

  const confirmMutation = useMutation({
    mutationFn: async () => {
      if (!result) throw new Error("Nothing to confirm");
      const slot =
        result.intent.startTime && result.conflicts.length === 0
          ? {
              startTime: result.intent.startTime,
              endTime: result.intent.endTime!,
            }
          : result.proposals[0];
      if (!slot) throw new Error("No time slot");
      return api("/scheduling/confirm", {
        body: {
          meetingRequestId: result.meetingRequestId,
          title: result.intent.title ?? "Meeting",
          startTime: slot.startTime,
          endTime: slot.endTime,
          attendees: result.intent.attendees,
          isFocusBlock: result.intent.intent === "focus_block",
        },
        headers: { "Idempotency-Key": crypto.randomUUID() },
      });
    },
    onSuccess: async () => {
      const msg = "Booked. Check your calendar.";
      setStatus(msg);
      await speak(msg);
      setResult(null);
    },
  });

  async function speak(text: string) {
    try {
      const tts = await api<{
        engine: string;
        audioBase64: string | null;
        mimeType?: string;
        text: string;
      }>("/voice/speak", { body: { text } });

      if (tts.audioBase64) {
        const audio = new Audio(
          `data:${tts.mimeType ?? "audio/mpeg"};base64,${tts.audioBase64}`,
        );
        await audio.play();
        return;
      }
    } catch {
      // browser fallback
    }

    if ("speechSynthesis" in window) {
      const utter = new SpeechSynthesisUtterance(text);
      window.speechSynthesis.cancel();
      window.speechSynthesis.speak(utter);
    }
  }

  function finishText(text: string) {
    const cleaned = text.trim();
    if (!cleaned) {
      setStatus("No speech detected.");
      return;
    }
    setTranscript(cleaned);
    if (mode === "notes") {
      setStatus("Asking your notes…");
      askNotes.mutate(cleaned);
    } else {
      setStatus("Parsing…");
      parseMutation.mutate(cleaned);
    }
  }

  function startBrowserSpeech() {
    const SpeechRecognitionCtor =
      window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SpeechRecognitionCtor) return false;
    const recognition = new SpeechRecognitionCtor();
    recognition.lang = "en-US";
    recognition.interimResults = true;
    recognition.continuous = false;
    recognition.onresult = (event) => {
      const text = Array.from(event.results)
        .map((r) => r[0]?.transcript ?? "")
        .join(" ")
        .trim();
      setTranscript(text);
      setPartial(text);
    };
    recognition.onerror = () => {
      setListening(false);
      setStatus("Speech recognition error. You can type instead.");
    };
    recognition.onend = () => {
      setListening(false);
    };
    recognitionRef.current = recognition;
    recognition.start();
    return true;
  }

  async function attachVad(stream: MediaStream) {
    const ctx = new AudioContext();
    audioCtxRef.current = ctx;
    const source = ctx.createMediaStreamSource(stream);
    const analyser = ctx.createAnalyser();
    analyser.fftSize = 512;
    source.connect(analyser);
    const data = new Uint8Array(analyser.frequencyBinCount);
    speakingRef.current = false;

    const tick = () => {
      if (!listening) return;
      analyser.getByteTimeDomainData(data);
      let sum = 0;
      for (let i = 0; i < data.length; i++) {
        const v = (data[i] - 128) / 128;
        sum += v * v;
      }
      const rms = Math.sqrt(sum / data.length);
      speakingRef.current = rms > VAD_THRESHOLD;
      requestAnimationFrame(tick);
    };
    requestAnimationFrame(tick);
  }

  async function startStreamingWhisper() {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    await attachVad(stream);
    const proto = window.location.protocol === "https:" ? "wss" : "ws";
    const ws = new WebSocket(`${proto}://${window.location.host}/api/v1/voice/stream`);
    ws.binaryType = "arraybuffer";
    wsRef.current = ws;

    await new Promise<void>((resolve, reject) => {
      ws.onopen = () => resolve();
      ws.onerror = () => reject(new Error("WebSocket failed"));
    });

    ws.send(JSON.stringify({ type: "start", mimeType: "audio/webm" }));
    ws.onmessage = (ev) => {
      try {
        const msg = JSON.parse(String(ev.data)) as {
          type: string;
          text?: string;
          message?: string;
        };
        if (msg.type === "partial" && msg.text) {
          setPartial(msg.text);
          setTranscript(msg.text);
        }
        if (msg.type === "final" && msg.text) {
          finishText(msg.text);
        }
        if (msg.type === "error") {
          setStatus(msg.message ?? "Streaming STT error");
        }
      } catch {
        // ignore
      }
    };

    const recorder = new MediaRecorder(stream, { mimeType: "audio/webm" });
    mediaRecorderRef.current = recorder;
    recorder.ondataavailable = (e) => {
      if (!e.data.size || !wsRef.current || wsRef.current.readyState !== WebSocket.OPEN) {
        return;
      }
      // Client VAD: only forward frames while speaking
      if (!speakingRef.current && e.data.size < 2000) return;
      e.data.arrayBuffer().then((buf) => wsRef.current?.send(buf));
    };
    recorder.onstop = () => {
      stream.getTracks().forEach((t) => t.stop());
      if (wsRef.current?.readyState === WebSocket.OPEN) {
        wsRef.current.send(JSON.stringify({ type: "end" }));
      }
    };
    recorder.start(400);
    setStatus("Streaming STT (Whisper) + VAD…");
  }

  async function startRecording() {
    setResult(null);
    setNotesAnswer(null);
    setTranscript("");
    setPartial("");
    setStatus("Listening…");
    setListening(true);

    if (voiceStatus.data?.streaming) {
      try {
        await startStreamingWhisper();
        return;
      } catch {
        setStatus("Streaming unavailable — falling back.");
      }
    }

    const started = startBrowserSpeech();
    if (started) return;

    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      await attachVad(stream);
      const recorder = new MediaRecorder(stream);
      chunksRef.current = [];
      recorder.ondataavailable = (e) => {
        if (e.data.size && speakingRef.current) chunksRef.current.push(e.data);
        else if (e.data.size) chunksRef.current.push(e.data);
      };
      recorder.onstop = async () => {
        stream.getTracks().forEach((t) => t.stop());
        const blob = new Blob(chunksRef.current, { type: "audio/webm" });
        const form = new FormData();
        form.append("audio", blob, "speech.webm");
        try {
          const res = await fetch("/api/v1/voice/transcribe", {
            method: "POST",
            credentials: "include",
            body: form,
          });
          const data = await res.json();
          if (!res.ok) {
            setStatus(data.message ?? "Transcription failed");
            return;
          }
          finishText(data.text);
        } catch {
          setStatus("Could not reach transcription service.");
        }
      };
      mediaRecorderRef.current = recorder;
      recorder.start();
    } catch {
      setListening(false);
      setStatus("Microphone permission denied.");
    }
  }

  function stopRecording() {
    setListening(false);
    recognitionRef.current?.stop();
    if (mediaRecorderRef.current?.state === "recording") {
      mediaRecorderRef.current.stop();
      return;
    }
    if (transcript.trim()) {
      finishText(transcript);
    }
  }

  if (!isAuthenticated) {
    return (
      <div className="space-y-4">
        <h1 className="font-[family-name:var(--font-display)] text-4xl">Voice</h1>
        <Link to="/login" className="text-[var(--color-accent)]">
          Sign in
        </Link>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-2xl space-y-8">
      <div className="space-y-3">
        <p className="text-sm font-medium uppercase tracking-[0.18em] text-[var(--color-accent)]">
          Voice assistant
        </p>
        <h1 className="font-[family-name:var(--font-display)] text-4xl md:text-5xl">
          Speak it into the calendar.
        </h1>
        <p className="text-[var(--color-ink-muted)]">{status}</p>
        <p className="text-xs text-[var(--color-ink-muted)]">
          STT:{" "}
          {voiceStatus.data?.streaming
            ? "Whisper stream + VAD"
            : voiceStatus.data?.whisper
              ? "Whisper upload"
              : "Browser speech"}
        </p>
      </div>

      <div className="flex gap-2 text-sm">
        <button
          type="button"
          onClick={() => setMode("schedule")}
          className={mode === "schedule" ? "font-medium" : "text-[var(--color-ink-muted)]"}
        >
          Schedule
        </button>
        <span className="text-[var(--color-ink-muted)]">·</span>
        <button
          type="button"
          onClick={() => setMode("notes")}
          className={mode === "notes" ? "font-medium" : "text-[var(--color-ink-muted)]"}
        >
          Ask notes
        </button>
      </div>

      <div className="flex flex-col items-center gap-4 rounded-3xl border border-[var(--color-line)] bg-white/90 p-8">
        <button
          type="button"
          onMouseDown={() => void startRecording()}
          onMouseUp={() => stopRecording()}
          onTouchStart={() => void startRecording()}
          onTouchEnd={() => stopRecording()}
          className={`flex h-28 w-28 items-center justify-center rounded-full text-sm font-medium text-white transition ${
            listening
              ? "bg-[var(--color-error)] scale-105"
              : "bg-[var(--color-accent)]"
          }`}
        >
          {listening ? "Release" : "Hold to talk"}
        </button>
        {(partial || transcript) && (
          <p className="w-full text-center text-sm text-[var(--color-ink-muted)]">
            {partial || transcript}
          </p>
        )}
        <textarea
          value={transcript}
          onChange={(e) => setTranscript(e.target.value)}
          rows={3}
          className="w-full rounded-2xl border border-[var(--color-line)] px-4 py-3 text-sm"
          placeholder="Or type what you said…"
        />
        <button
          type="button"
          disabled={!transcript.trim() || parseMutation.isPending || askNotes.isPending}
          onClick={() => finishText(transcript)}
          className="rounded-full bg-[var(--color-ink)] px-5 py-2.5 text-sm font-medium text-white disabled:opacity-50"
        >
          {mode === "notes" ? "Ask notes" : "Parse transcript"}
        </button>
      </div>

      {notesAnswer && (
        <pre className="whitespace-pre-wrap rounded-2xl border border-[var(--color-line)] bg-white/90 p-5 text-sm">
          {notesAnswer}
        </pre>
      )}

      {result && mode === "schedule" && (
        <div className="space-y-4 rounded-2xl border border-[var(--color-line)] bg-white/90 p-5">
          <p className="text-sm">
            Intent: <strong>{result.intent.intent}</strong> ·{" "}
            {result.intent.title}
          </p>
          {result.conflicts.length > 0 && (
            <p className="text-sm text-[var(--color-warn)]">
              Conflicts: {result.conflicts.map((c) => c.title).join(", ")}
            </p>
          )}
          <button
            type="button"
            disabled={confirmMutation.isPending}
            onClick={() => confirmMutation.mutate()}
            className="rounded-full bg-[var(--color-accent)] px-5 py-2.5 text-sm font-medium text-white"
          >
            Confirm booking
          </button>
        </div>
      )}
    </div>
  );
}

declare global {
  interface Window {
    SpeechRecognition?: typeof SpeechRecognition;
    webkitSpeechRecognition?: typeof SpeechRecognition;
  }
}
