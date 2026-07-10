import { Stack } from "expo-router";
import { StatusBar } from "expo-status-bar";
import { AuthProvider } from "../src/auth/AuthContext";

export default function RootLayout() {
  return (
    <AuthProvider>
      <StatusBar style="dark" />
      <Stack
        screenOptions={{
          headerStyle: { backgroundColor: "#f3f6f4" },
          headerTintColor: "#0f1c1a",
          headerTitleStyle: { fontWeight: "600" },
          contentStyle: { backgroundColor: "#f3f6f4" },
        }}
      >
        <Stack.Screen name="index" options={{ title: "Meet" }} />
        <Stack.Screen name="calendar" options={{ title: "Calendar" }} />
        <Stack.Screen name="schedule" options={{ title: "Schedule" }} />
      </Stack>
    </AuthProvider>
  );
}
