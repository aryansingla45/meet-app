import { Router } from "express";
import { prisma } from "@meet/database";
import { requireAuth } from "../../middleware/auth.js";
import { AppError } from "../../middleware/error.js";
import {
  enqueueCalendarSync,
  scheduleRecurringSync,
} from "../../jobs/sync-queue.js";
import {
  googleConfigured,
  microsoftConfigured,
} from "../../config/env.js";
import { getGoogleAuthUrl } from "../auth/google.js";
import { getMicrosoftAuthUrl } from "../auth/microsoft.js";

export const calendarsRouter = Router();

calendarsRouter.use(requireAuth);

calendarsRouter.get("/", async (req, res) => {
  const calendars = await prisma.calendar.findMany({
    where: { userId: req.user!.id },
    orderBy: [{ isPrimary: "desc" }, { createdAt: "asc" }],
  });
  res.json({
    calendars: calendars.map((c) => ({
      id: c.id,
      provider: c.provider,
      name: c.name,
      isPrimary: c.isPrimary,
      syncEnabled: c.syncEnabled,
      lastSyncedAt: c.lastSyncedAt,
      externalCalendarId: c.externalCalendarId,
    })),
  });
});

calendarsRouter.post("/connect/google", async (req, res) => {
  if (!googleConfigured()) {
    throw new AppError(
      503,
      "google_not_configured",
      "Google OAuth is not configured",
    );
  }
  const url = getGoogleAuthUrl(`connect:${req.user!.id}`);
  res.json({ url });
});

calendarsRouter.post("/connect/outlook", async (req, res) => {
  if (!microsoftConfigured()) {
    throw new AppError(
      503,
      "microsoft_not_configured",
      "Microsoft OAuth is not configured",
    );
  }
  const url = getMicrosoftAuthUrl(`connect:${req.user!.id}`);
  res.json({ url });
});

calendarsRouter.post("/:id/sync", async (req, res, next) => {
  try {
    const calendar = await prisma.calendar.findFirst({
      where: { id: req.params.id, userId: req.user!.id },
    });
    if (!calendar) {
      throw new AppError(404, "not_found", "Calendar not found");
    }
    if (!calendar.accessToken) {
      throw new AppError(
        400,
        "no_token",
        "This calendar has no OAuth tokens. Reconnect the provider to sync.",
      );
    }
    await enqueueCalendarSync(calendar.id);
    await scheduleRecurringSync(calendar.id);
    res.json({ queued: true, calendarId: calendar.id });
  } catch (err) {
    next(err);
  }
});

calendarsRouter.patch("/:id", async (req, res, next) => {
  try {
    const calendar = await prisma.calendar.findFirst({
      where: { id: req.params.id, userId: req.user!.id },
    });
    if (!calendar) {
      throw new AppError(404, "not_found", "Calendar not found");
    }
    const syncEnabled =
      typeof req.body.syncEnabled === "boolean"
        ? req.body.syncEnabled
        : undefined;
    const updated = await prisma.calendar.update({
      where: { id: calendar.id },
      data: { syncEnabled },
    });
    res.json({ calendar: updated });
  } catch (err) {
    next(err);
  }
});

calendarsRouter.delete("/:id", async (req, res, next) => {
  try {
    const calendar = await prisma.calendar.findFirst({
      where: { id: req.params.id, userId: req.user!.id },
    });
    if (!calendar) {
      throw new AppError(404, "not_found", "Calendar not found");
    }
    await prisma.calendar.delete({ where: { id: calendar.id } });
    res.json({ ok: true });
  } catch (err) {
    next(err);
  }
});
