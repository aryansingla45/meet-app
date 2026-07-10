import { Link } from "expo-router";
import {
  ActivityIndicator,
  Pressable,
  StyleSheet,
  Text,
  View,
} from "react-native";
import { useAuth } from "../src/auth/AuthContext";
import { API_URL } from "../src/lib/config";

export default function HomeScreen() {
  const { user, loading, loginDemo, logout } = useAuth();

  if (loading) {
    return (
      <View style={styles.center}>
        <ActivityIndicator color="#1a6b5c" />
      </View>
    );
  }

  return (
    <View style={styles.container}>
      <Text style={styles.brand}>Meet</Text>
      <Text style={styles.subtitle}>
        AI calendar assistant on your phone.
      </Text>

      {user ? (
        <>
          <Text style={styles.meta}>
            Signed in as {user.name ?? user.email}
          </Text>
          <Link href="/calendar" asChild>
            <Pressable style={styles.primaryBtn}>
              <Text style={styles.primaryText}>Open calendar</Text>
            </Pressable>
          </Link>
          <Link href="/schedule" asChild>
            <Pressable style={styles.secondaryBtn}>
              <Text style={styles.secondaryText}>Schedule with AI</Text>
            </Pressable>
          </Link>
          <Pressable onPress={() => void logout()} style={styles.linkBtn}>
            <Text style={styles.linkText}>Log out</Text>
          </Pressable>
        </>
      ) : (
        <>
          <Text style={styles.meta}>
            API: {API_URL}
          </Text>
          <Pressable style={styles.primaryBtn} onPress={() => void loginDemo()}>
            <Text style={styles.primaryText}>Continue as demo user</Text>
          </Pressable>
          <Text style={styles.hint}>
            For a physical device, set EXPO_PUBLIC_API_URL to your computer&apos;s
            LAN address.
          </Text>
        </>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    padding: 24,
    gap: 14,
    justifyContent: "center",
  },
  center: { flex: 1, alignItems: "center", justifyContent: "center" },
  brand: {
    fontSize: 48,
    fontWeight: "700",
    color: "#0f1c1a",
    letterSpacing: -1,
  },
  subtitle: { fontSize: 18, color: "#3d524e", marginBottom: 12 },
  meta: { color: "#3d524e", marginBottom: 8 },
  hint: { color: "#3d524e", fontSize: 13, lineHeight: 18 },
  primaryBtn: {
    backgroundColor: "#1a6b5c",
    paddingVertical: 14,
    paddingHorizontal: 18,
    borderRadius: 999,
    alignItems: "center",
  },
  primaryText: { color: "#fff", fontWeight: "600" },
  secondaryBtn: {
    backgroundColor: "#fff",
    borderWidth: 1,
    borderColor: "#c5d4cf",
    paddingVertical: 14,
    paddingHorizontal: 18,
    borderRadius: 999,
    alignItems: "center",
  },
  secondaryText: { color: "#0f1c1a", fontWeight: "600" },
  linkBtn: { paddingVertical: 8, alignItems: "center" },
  linkText: { color: "#1a6b5c", fontWeight: "500" },
});
