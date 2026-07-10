import {
  Outlet,
  createRootRoute,
  createRoute,
  createRouter,
} from "@tanstack/react-router";
import { HomePage } from "./features/home/HomePage";
import { LoginPage } from "./features/auth/LoginPage";
import { VerifyEmailPage } from "./features/auth/VerifyEmailPage";
import { CalendarPage } from "./features/calendar/CalendarPage";
import { SchedulePage } from "./features/scheduling/SchedulePage";
import { SettingsPage } from "./features/settings/SettingsPage";
import { InsightsPage } from "./features/insights/InsightsPage";
import { VoicePage } from "./features/voice/VoicePage";
import { NotesPage } from "./features/notes/NotesPage";
import { BotsPage } from "./features/bots/BotsPage";
import { CoachPage } from "./features/coach/CoachPage";
import { AppShell } from "./components/AppShell";
import { AuthProvider } from "./features/auth/AuthProvider";

function RootLayout() {
  return (
    <AuthProvider>
      <AppShell>
        <Outlet />
      </AppShell>
    </AuthProvider>
  );
}

const rootRoute = createRootRoute({
  component: RootLayout,
});

const indexRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/",
  component: HomePage,
});

const loginRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/login",
  component: LoginPage,
});

const verifyEmailRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/verify-email",
  component: VerifyEmailPage,
  validateSearch: (search: Record<string, unknown>) => ({
    verified: typeof search.verified === "string" ? search.verified : undefined,
    email: typeof search.email === "string" ? search.email : undefined,
  }),
});

const calendarRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/calendar",
  component: CalendarPage,
});

const scheduleRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/schedule",
  component: SchedulePage,
});

const voiceRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/voice",
  component: VoicePage,
});

const notesRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/notes",
  component: NotesPage,
});

const botsRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/bots",
  component: BotsPage,
});

const coachRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/coach",
  component: CoachPage,
});

const settingsRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/settings",
  component: SettingsPage,
});

const insightsRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/insights",
  component: InsightsPage,
});

const routeTree = rootRoute.addChildren([
  indexRoute,
  loginRoute,
  verifyEmailRoute,
  calendarRoute,
  scheduleRoute,
  voiceRoute,
  notesRoute,
  botsRoute,
  coachRoute,
  insightsRoute,
  settingsRoute,
]);

export const router = createRouter({ routeTree });

declare module "@tanstack/react-router" {
  interface Register {
    router: typeof router;
  }
}
