import { Router } from "express";
import { healthRouter } from "./health.js";
import { authRouter } from "../modules/auth/routes.js";
import { calendarsRouter } from "../modules/calendars/routes.js";
import { eventsRouter } from "../modules/events/routes.js";
import { schedulingRouter } from "../modules/scheduling/routes.js";
import { usersRouter } from "../modules/users/routes.js";
import { notificationsRouter } from "../modules/notifications/routes.js";
import { analyticsRouter } from "../modules/analytics/routes.js";
import { voiceRouter } from "../modules/voice/routes.js";
import { notesRouter } from "../modules/notes/routes.js";
import { slackRouter } from "../modules/slack/routes.js";
import { metricsRouter, bumpRequestCount } from "./metrics.js";
import { apiRateLimiter } from "../middleware/rate-limit.js";

export const apiRouter = Router();

apiRouter.use((_req, _res, next) => {
  bumpRequestCount();
  next();
});
apiRouter.use(apiRateLimiter);
apiRouter.use("/health", healthRouter);
apiRouter.use("/metrics", metricsRouter);
apiRouter.use("/auth", authRouter);
apiRouter.use("/calendars", calendarsRouter);
apiRouter.use("/events", eventsRouter);
apiRouter.use("/scheduling", schedulingRouter);
apiRouter.use("/users", usersRouter);
apiRouter.use("/notifications", notificationsRouter);
apiRouter.use("/analytics", analyticsRouter);
apiRouter.use("/voice", voiceRouter);
apiRouter.use("/notes", notesRouter);
apiRouter.use("/slack", slackRouter);

apiRouter.get("/", (_req, res) => {
  res.json({
    name: "Meet API",
    version: "v1",
    endpoints: [
      "/api/v1/health",
      "/api/v1/auth",
      "/api/v1/calendars",
      "/api/v1/events",
      "/api/v1/scheduling",
      "/api/v1/users",
      "/api/v1/notifications",
      "/api/v1/analytics",
      "/api/v1/voice",
      "/api/v1/notes",
      "/api/v1/slack",
      "/api/v1/metrics",
    ],
  });
});
