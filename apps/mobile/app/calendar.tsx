import { useCallback, useEffect, useMemo, useState } from "react";
import {
  ActivityIndicator,
  FlatList,
  RefreshControl,
  StyleSheet,
  Text,
  View,
} from "react-native";
import { addDays, format, parseISO, startOfDay } from "date-fns";
import { Redirect } from "expo-router";
import { useAuth } from "../src/auth/AuthContext";
import { api } from "../src/lib/api";

type EventItem = {
  id: string;
  title: string;
  startTime: string;
  endTime: string;
  isFocusBlock: boolean;
};

export default function CalendarScreen() {
  const { user, loading: authLoading } = useAuth();
  const [events, setEvents] = useState<EventItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const range = useMemo(() => {
    const from = startOfDay(new Date());
    const to = addDays(from, 14);
    return { from, to };
  }, []);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await api<{ events: EventItem[] }>(
        `/events?from=${encodeURIComponent(range.from.toISOString())}&to=${encodeURIComponent(range.to.toISOString())}`,
      );
      setEvents(data.events);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load");
    } finally {
      setLoading(false);
    }
  }, [range.from, range.to]);

  useEffect(() => {
    if (user) void load();
  }, [user, load]);

  if (authLoading) {
    return (
      <View style={styles.center}>
        <ActivityIndicator color="#1a6b5c" />
      </View>
    );
  }

  if (!user) return <Redirect href="/" />;

  return (
    <View style={styles.container}>
      <Text style={styles.heading}>Next 2 weeks</Text>
      {loading && events.length === 0 ? (
        <ActivityIndicator color="#1a6b5c" />
      ) : (
        <FlatList
          data={events}
          keyExtractor={(item) => item.id}
          refreshControl={
            <RefreshControl refreshing={loading} onRefresh={() => void load()} />
          }
          ListEmptyComponent={
            <Text style={styles.empty}>
              {error ?? "No upcoming events. Try Schedule."}
            </Text>
          }
          renderItem={({ item }) => (
            <View
              style={[
                styles.card,
                item.isFocusBlock ? styles.focusCard : styles.meetingCard,
              ]}
            >
              <Text
                style={[
                  styles.cardTitle,
                  item.isFocusBlock ? styles.focusTitle : styles.meetingTitle,
                ]}
              >
                {item.title}
              </Text>
              <Text
                style={[
                  styles.cardMeta,
                  item.isFocusBlock ? styles.focusTitle : styles.meetingMeta,
                ]}
              >
                {format(parseISO(item.startTime), "EEE, MMM d · h:mm a")} –{" "}
                {format(parseISO(item.endTime), "h:mm a")}
              </Text>
            </View>
          )}
        />
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, padding: 16 },
  center: { flex: 1, alignItems: "center", justifyContent: "center" },
  heading: {
    fontSize: 22,
    fontWeight: "700",
    color: "#0f1c1a",
    marginBottom: 12,
  },
  empty: { color: "#3d524e", marginTop: 24 },
  card: {
    borderRadius: 14,
    padding: 14,
    marginBottom: 10,
  },
  meetingCard: { backgroundColor: "#0f1c1a" },
  focusCard: { backgroundColor: "#d8ebe6" },
  cardTitle: { fontWeight: "600", fontSize: 16 },
  meetingTitle: { color: "#fff" },
  focusTitle: { color: "#1a6b5c" },
  cardMeta: { marginTop: 4, fontSize: 13 },
  meetingMeta: { color: "rgba(255,255,255,0.8)" },
});
