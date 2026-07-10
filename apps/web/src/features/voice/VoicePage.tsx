import { useEffect, useRef, useState } from "react";
import { useMutation } from "@tanstack/react-query";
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

export function VoicePage() {
  const { isAuthenticated, user } = useAuth();
  const [listening, setListening] = useState(false);
  const [transcript, setTranscript] = useState("");
  const [status, setStatus] = useState("Tap the mic and speak a scheduling request.");
  const [result, setResult] = useState<VoiceParseResult | null>(null);
  const recognitionRef = useRef<SpeechRecognition | null>(null);
  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const chunksRef = useRef<Blob[]>([]);

  useEffect(() => {
    return () => {
      recognitionRef.current?.stop();
      mediaRecorderRef.current?.stop();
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

  function startBrowserSpeech() {
    const SpeechRecognitionCtor =
      window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SpeechRecognitionCtor) {
      setStatus("Speech recognition not supported. Try Chrome, or type below.");
      return false;
    }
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

  async function startRecording() {
    setResult(null);
    setTranscript("");
    setStatus("Listening…");
    setListening(true);

    const started = startBrowserSpeech();
    if (started) return;

    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const recorder = new MediaRecorder(stream);
      chunksRef.current = [];
      recorder.ondataavailable = (e) => {
        if (e.data.size) chunksRef.current.push(e.data);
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
          setTranscript(data.text);
          setStatus("Transcribed. Parsing…");
          parseMutation.mutate(data.text);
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
      setStatus("Parsing…");
      parseMutation.mutate(transcript.trim());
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
        <textarea
          value={transcript}
          onChange={(e) => setTranscript(e.target.value)}
          rows={3}
          className="w-full rounded-2xl border border-[var(--color-line)] px-4 py-3 text-sm"
          placeholder="Or type what you said…"
        />
        <button
          type="button"
          disabled={!transcript.trim() || parseMutation.isPending}
          onClick={() => parseMutation.mutate(transcript.trim())}
          className="rounded-full bg-[var(--color-ink)] px-5 py-2.5 text-sm font-medium text-white disabled:opacity-50"
        >
          Parse transcript
        </button>
      </div>

      {result && (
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
