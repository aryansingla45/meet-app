import { useState } from "react";
import {
  ActivityIndicator,
  Pressable,
  StyleSheet,
  Text,
  TextInput,
  View,
} from "react-native";
import { Redirect } from "expo-router";
import type { ParsedIntent, TimeSlot } from "@meet/shared";
import { useAuth } from "../src/auth/AuthContext";
import { api } from "../src/lib/api";

type ParseResponse = {
  meetingRequestId: string;
  intent: ParsedIntent;
  conflicts: Array<{ id: string; title: string }>;
  proposals: TimeSlot[];
};

export default function ScheduleScreen() {
  const { user, loading: authLoading } = useAuth();
  const [text, setText] = useState(
    "Block 2 hours tomorrow morning for deep work",
  );
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [result, setResult] = useState<ParseResponse | null>(null);

  if (authLoading) {
    return (
      <View style={styles.center}>
        <ActivityIndicator color="#1a6b5c" />
      </View>
    );
  }

  if (!user) return <Redirect href="/" />;

  async function parse() {
    setBusy(true);
    setMessage(null);
    try {
      const data = await api<ParseResponse>("/scheduling/parse-request", {
        body: { text, timezone: user!.timezone },
      });
      setResult(data);
    } catch (err) {
      setMessage(err instanceof Error ? err.message : "Parse failed");
    } finally {
      setBusy(false);
    }
  }

  async function confirm() {
    if (!result) return;
    const slot =
      result.intent.startTime &&
      result.intent.endTime &&
      result.conflicts.length === 0
        ? {
            startTime: result.intent.startTime,
            endTime: result.intent.endTime,
          }
        : result.proposals[0];

    if (!slot) {
      setMessage("No available slot to book");
      return;
    }

    setBusy(true);
    try {
      await api("/scheduling/confirm", {
        body: {
          meetingRequestId: result.meetingRequestId,
          title: result.intent.title ?? "Meeting",
          startTime: slot.startTime,
          endTime: slot.endTime,
          attendees: result.intent.attendees,
          isFocusBlock: result.intent.intent === "focus_block",
        },
        headers: {
          "Idempotency-Key": `${Date.now()}-${Math.random().toString(16).slice(2)}`,
        },
      });
      setMessage("Booked. Check Calendar.");
      setResult(null);
    } catch (err) {
      setMessage(err instanceof Error ? err.message : "Booking failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <View style={styles.container}>
      <Text style={styles.heading}>Natural language</Text>
      <TextInput
        value={text}
        onChangeText={setText}
        multiline
        style={styles.input}
        placeholderTextColor="#3d524e"
      />
      <Pressable
        style={[styles.primaryBtn, busy && styles.disabled]}
        disabled={busy}
        onPress={() => void parse()}
      >
        <Text style={styles.primaryText}>
          {busy ? "Working…" : "Parse request"}
        </Text>
      </Pressable>

      {message && <Text style={styles.message}>{message}</Text>}

      {result && (
        <View style={styles.card}>
          <Text style={styles.cardTitle}>
            {result.intent.intent} · {result.intent.title}
          </Text>
          {result.conflicts.length > 0 && (
            <Text style={styles.warn}>
              Conflicts: {result.conflicts.map((c) => c.title).join(", ")}
            </Text>
          )}
          <Text style={styles.meta}>
            Duration: {result.intent.durationMinutes ?? "—"} min · Confidence:{" "}
            {Math.round(result.intent.confidence * 100)}%
          </Text>
          <Pressable
            style={styles.secondaryBtn}
            disabled={busy}
            onPress={() => void confirm()}
          >
            <Text style={styles.secondaryText}>Confirm & book</Text>
          </Pressable>
        </View>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, padding: 16, gap: 12 },
  center: { flex: 1, alignItems: "center", justifyContent: "center" },
  heading: { fontSize: 22, fontWeight: "700", color: "#0f1c1a" },
  input: {
    minHeight: 110,
    borderWidth: 1,
    borderColor: "#c5d4cf",
    borderRadius: 16,
    padding: 14,
    backgroundColor: "#fff",
    color: "#0f1c1a",
    textAlignVertical: "top",
  },
  primaryBtn: {
    backgroundColor: "#1a6b5c",
    paddingVertical: 14,
    borderRadius: 999,
    alignItems: "center",
  },
  primaryText: { color: "#fff", fontWeight: "600" },
  secondaryBtn: {
    marginTop: 12,
    backgroundColor: "#0f1c1a",
    paddingVertical: 12,
    borderRadius: 999,
    alignItems: "center",
  },
  secondaryText: { color: "#fff", fontWeight: "600" },
  disabled: { opacity: 0.6 },
  message: { color: "#1a6b5c" },
  card: {
    backgroundColor: "#fff",
    borderRadius: 16,
    borderWidth: 1,
    borderColor: "#c5d4cf",
    padding: 16,
  },
  cardTitle: { fontWeight: "700", color: "#0f1c1a", fontSize: 16 },
  meta: { marginTop: 8, color: "#3d524e" },
  warn: { marginTop: 8, color: "#b45309" },
});
